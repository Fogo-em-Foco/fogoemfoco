import type { CustomLayerInterface, ImageSource, Map as MapboxMap } from 'mapbox-gl'
import { windAt, type WindField } from '../data/wind'

/* O vento como no earth.nullschool.net: linhas finas que andam devagar, deixam um rastro que se apaga e
   ficam mais claras onde o vento é forte. Um fundo de cor, leve, só aparece no vento forte. Os números vêm do
   código aberto dele (MIT, Cameron Beccario). Tudo dentro do globo, embaixo dos nomes e das detecções. */

const LAYER = 'wind'
const SPEED = 'wind-speed'
const CREDIT = 'wind-credit'

/** Pontos do rastro e o tempo entre eles: cada linha mostra os últimos 3 s do caminho. */
const TRAIL = 16
const TRAIL_STEP_S = 0.2
const LIFE_S = { min: 4, spread: 1.5 }
const FADE_S = { in: 0.2, out: 1 }
const LIMIT_LATITUDE = 84
const STREAKS = { min: 300, max: 3500 }
/** Área de mapa para cada linha e espessura, em pixels. */
const AREA = 82
const WIDTH = 1.7
/** Do cinza ao branco: o vento mais forte que isto não fica mais claro. */
const BRIGHTEST_MS = 17
const strengthOf = (metersPerSecond: number) => (85 + 170 * Math.min(1, metersPerSecond / BRIGHTEST_MS)) / 255
/** Quanto o zoom pode mudar durante a vida de uma linha: o rastro antigo ficaria fora de escala.
    Cada uma tem o seu limite, e quem sai volta em momentos diferentes: juntas, piscariam. */
const zoomDrift = (index: number) => 0.4 + ((index % 16) / 15) * 0.5
const COMEBACK_S = 1.2
/** Em quantos quadros todas as linhas são conferidas. */
const CHECK_FRAMES = 24

/** Pixels por segundo na tela, proporcional ao vento. Cresce com o globo, até um limite: de muito perto
    as linhas atravessariam a tela. */
export const screenSpeed = (metersPerSecond: number, pixelsPerDegree: number, height: number) =>
  Math.min(4, (pixelsPerDegree * Math.min(height, (360 / Math.PI) * pixelsPerDegree)) / 2400) * metersPerSecond

/** O fundo de cor, em m/s: antes do primeiro valor não aparece, no segundo chega ao verde e para.
    Amarelo e vermelho ficam de fora: são as cores das detecções. */
export const COLOR_FROM_MS = 15 / 3.6
export const COLOR_FULL_MS = 50 / 3.6
export const speedCover = (metersPerSecond: number) =>
  Math.min(1, Math.max(0, (metersPerSecond - COLOR_FROM_MS) / (COLOR_FULL_MS - COLOR_FROM_MS)))

/** Do azul ao verde. */
export function speedColor(metersPerSecond: number): [number, number, number] {
  const angle = (Math.min(metersPerSecond, COLOR_FULL_MS) / 45) * 1.25 * Math.PI
  return [0, Math.round(Math.sin(angle) * 165), Math.round(Math.cos(angle) * 165)]
}

/** Do melhor para o mais leve: intervalo entre quadros e fração dos riscos. Desce um degrau quando
    a máquina não acompanha. */
const LEVELS = [
  { interval: 16, share: 1 },
  { interval: 16, share: 0.6 },
  { interval: 33, share: 0.6 },
  { interval: 33, share: 0.35 },
  { interval: 33, share: 0.2 },
]
const FRAMES_MEASURED = 40

/** Escolhe o degrau pelo tempo entre quadros, em ms. */
export class Pace {
  level: number
  private gaps: number[] = []
  private slow = 0

  constructor(level: number) {
    this.level = level
  }

  add(gap: number) {
    // Aba escondida. Um aparelho muito lento fica abaixo disto e precisa ser medido.
    if (gap > 1000) return
    if (this.gaps.push(gap) < FRAMES_MEASURED) return
    const median = this.gaps.sort((a, b) => a - b)[FRAMES_MEASURED / 2]
    this.gaps = []
    // Um engasgo ao carregar não conta: só desce se a lentidão se repetir.
    this.slow = median > Math.max(24, LEVELS[this.level].interval * 1.4) ? this.slow + 1 : 0
    if (this.slow < 2 || this.level === LEVELS.length - 1) return
    this.slow = 0
    this.level++
  }
}

// Cada trecho leva quatro pontos (x, y), o avanço no rastro das duas pontas e a força do risco.
const FLOATS = 11

const RADIANS = Math.PI / 180
const mercatorY = (latitude: number) => 0.5 - Math.log(Math.tan(Math.PI / 4 + (latitude * RADIANS) / 2)) / (2 * Math.PI)

const VERTEX = `#version 300 es
in vec2 a_before;
in vec2 a_from;
in vec2 a_to;
in vec2 a_after;
in vec2 a_progress;
in float a_strength;
uniform mat4 u_mercator;
uniform mat4 u_globe;
uniform vec3 u_camera;
uniform float u_flat;
uniform vec2 u_center;
uniform float u_ratio;
uniform vec2 u_viewport;
uniform float u_width;
out float v_side;
out float v_half;
out float v_alpha;
const float PI = 3.141592653589793;

// Posição na tela, e o quanto o ponto está do lado visível do globo.
vec4 place(vec2 mercator, out float visible) {
  visible = 1.0;
  float x = mercator.x - floor(mercator.x - u_center.x + 0.5);
  vec4 onMap = u_mercator * vec4((vec2(x, mercator.y) - u_center) * u_ratio + u_center, 0.0, 1.0);
  if (u_flat >= 1.0) return onMap;
  float longitude = (mercator.x - 0.5) * 2.0 * PI;
  float latitude = 2.0 * atan(exp((0.5 - mercator.y) * 2.0 * PI)) - PI / 2.0;
  vec3 normal = vec3(cos(latitude) * sin(longitude), -sin(latitude), cos(latitude) * cos(longitude));
  visible = mix(smoothstep(1.0, 1.25, dot(normal, u_camera)), 1.0, u_flat);
  vec4 onGlobe = u_globe * vec4(normal * (4096.0 / PI), 1.0);
  return u_flat > 0.0 ? mix(onGlobe / onGlobe.w, onMap / onMap.w, u_flat) : onGlobe;
}

vec2 onScreen(vec4 position) {
  return position.xy / position.w * u_viewport * 0.5;
}

void main() {
  float seenFrom;
  float seenTo;
  float unused;
  vec4 from = place(a_from, seenFrom);
  vec4 to = place(a_to, seenTo);
  vec2 start = onScreen(from);
  vec2 end = onScreen(to);
  float seen = min(seenFrom, seenTo) * a_strength;
  // Os quatro cantos do trecho decidem juntos, só com valores iguais para todos. Quando cada ponta
  // decidia por si, dois cantos ficavam no lugar e dois iam para fora: uma linha reta pela tela.
  if (seen <= 0.0 || from.w <= 0.0 || to.w <= 0.0 || distance(start, end) < 0.01) {
    gl_Position = vec4(0.0, 0.0, 0.0, 1.0);
    v_side = 0.0;
    v_half = 0.0;
    v_alpha = 0.0;
    return;
  }
  bool atEnd = gl_VertexID > 1;
  // A direção em cada ponta considera o trecho vizinho: a curva sai lisa, sem emendas.
  vec2 along = atEnd ? onScreen(place(a_after, unused)) - start : end - onScreen(place(a_before, unused));
  if (length(along) < 0.01) along = end - start;
  vec2 across = normalize(vec2(-along.y, along.x));
  float progress = atEnd ? a_progress.y : a_progress.x;
  v_side = (gl_VertexID & 1) == 0 ? -1.0 : 1.0;
  // Espessura igual do começo ao fim: o rastro só se apaga, 3% a cada 40 ms.
  v_half = u_width * 0.5;
  v_alpha = seen * 0.8 * pow(0.97, (1.0 - progress) * 75.0) * smoothstep(0.0, 0.2, progress);
  vec4 position = atEnd ? to : from;
  gl_Position = vec4(position.xy / position.w + across * v_side * v_half * 2.0 / u_viewport, 0.0, 1.0);
}`

const FRAGMENT = `#version 300 es
precision highp float;
in float v_side;
in float v_half;
in float v_alpha;
out vec4 color;
void main() {
  color = vec4(1.0 - smoothstep(v_half - 0.7, v_half, abs(v_side) * v_half)) * v_alpha;
}`

function multiply(a: ArrayLike<number>, b: ArrayLike<number>): number[] {
  return Array.from({ length: 16 }, (_, at) => {
    const row = at % 4
    const column = at - row
    return a[row] * b[column] + a[row + 4] * b[column + 1] + a[row + 8] * b[column + 2] + a[row + 12] * b[column + 3]
  })
}

/** Onde está a câmera, em raios da Terra: o único ponto que a matriz leva a x = y = w = 0. */
export function cameraOf(m: ArrayLike<number>): [number, number, number] {
  const [a, b, c] = [0, 1, 3].map((row) => [m[row], m[row + 4], m[row + 8], -m[row + 12]])
  const minor = (i: number, j: number, k: number) =>
    a[i] * (b[j] * c[k] - b[k] * c[j]) - a[j] * (b[i] * c[k] - b[k] * c[i]) + a[k] * (b[i] * c[j] - b[j] * c[i])
  const whole = minor(0, 1, 2) * (4096 / Math.PI)
  return [minor(3, 1, 2) / whole, minor(0, 3, 2) / whole, minor(0, 1, 3) / whole]
}

function compile(gl: WebGL2RenderingContext): WebGLProgram {
  const program = gl.createProgram()
  for (const [type, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, FRAGMENT],
  ] as const) {
    const shader = gl.createShader(type)!
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    gl.attachShader(program, shader)
    gl.deleteShader(shader)
  }
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) console.warn('Vento:', gl.getProgramInfoLog(program))
  return program
}

type Resources = { program: WebGLProgram; buffer: WebGLBuffer; array: WebGLVertexArrayObject; uniform: (name: string) => WebGLUniformLocation | null }

class WindLayer implements CustomLayerInterface {
  readonly id = LAYER
  readonly type = 'custom'
  readonly renderingMode = '2d'
  field: WindField

  private map: MapboxMap
  private pace: Pace
  private count = 0
  private longitude = new Float64Array(STREAKS.max)
  private latitude = new Float64Array(STREAKS.max)
  private age = new Float64Array(STREAKS.max)
  private life = new Float64Array(STREAKS.max)
  private force = new Float32Array(STREAKS.max)
  private bornZoom = new Float64Array(STREAKS.max)
  private trail = new Float32Array(STREAKS.max * TRAIL * 2)
  private vertices = new Float32Array(STREAKS.max * (TRAIL - 1) * FLOATS)
  private resources: Resources | null = null
  private camera: [number, number, number] | null = null
  private lastFrame = 0
  private sinceStep = 0
  private turn = 0
  private timer: number | undefined

  constructor(map: MapboxMap, field: WindField) {
    this.map = map
    this.field = field
    // Celular e tablet começam mais leves.
    this.pace = new Pace(window.matchMedia('(pointer: coarse)').matches ? 2 : 0)
  }

  onAdd(_: MapboxMap, gl: WebGL2RenderingContext) {
    this.createResources(gl)
    this.map.on('webglcontextrestored', this.restore)
  }

  onRemove(_: MapboxMap, gl: WebGL2RenderingContext) {
    this.stop()
    this.map.off('webglcontextrestored', this.restore)
    if (!this.resources) return
    gl.deleteProgram(this.resources.program)
    gl.deleteBuffer(this.resources.buffer)
    gl.deleteVertexArray(this.resources.array)
    this.resources = null
  }

  stop() {
    window.clearTimeout(this.timer)
  }

  /** O vento da hora nova: os riscos seguem de onde estão, então nada pisca. */
  update(field: WindField) {
    this.field = field
    this.map.triggerRepaint()
  }

  private restore = () => {
    this.resources = null
    this.map.triggerRepaint()
  }

  private createResources(gl: WebGL2RenderingContext): Resources {
    const program = compile(gl)
    const buffer = gl.createBuffer()
    const array = gl.createVertexArray()
    gl.bindVertexArray(array)
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
    gl.bufferData(gl.ARRAY_BUFFER, this.vertices.byteLength, gl.DYNAMIC_DRAW)
    let offset = 0
    for (const [name, size] of [
      ['a_before', 2],
      ['a_from', 2],
      ['a_to', 2],
      ['a_after', 2],
      ['a_progress', 2],
      ['a_strength', 1],
    ] as const) {
      const at = gl.getAttribLocation(program, name)
      gl.enableVertexAttribArray(at)
      gl.vertexAttribPointer(at, size, gl.FLOAT, false, FLOATS * 4, offset)
      gl.vertexAttribDivisor(at, 1)
      offset += size * 4
    }
    gl.bindVertexArray(null)
    this.resources = { program, buffer, array, uniform: (name) => gl.getUniformLocation(program, name) }
    return this.resources
  }

  private wanted(): number {
    const { clientWidth, clientHeight } = this.map.getContainer()
    // De longe, o globo é um disco menor que a tela.
    const disc = Math.PI * (1 / (RADIANS * this.degreesPerPixel())) ** 2
    const full = Math.min(STREAKS.max, Math.min(disc, clientWidth * clientHeight) / AREA)
    return Math.round(Math.max(STREAKS.min, full * LEVELS[this.pace.level].share))
  }

  /** Graus por pixel no meio da tela, medidos no próprio mapa: globo e mapa plano têm escalas diferentes. */
  private degreesPerPixel(): number {
    const { lng, lat } = this.map.getCenter()
    const sample = 20 / 2 ** this.map.getZoom()
    const [here, there] = [lat, lat - Math.sign(lat || 1) * sample].map((latitude) => this.map.project([lng, latitude]))
    return sample / Math.hypot(there.x - here.x, there.y - here.y)
  }

  private visible(longitude: number, latitude: number): boolean {
    if (this.camera) {
      const [x, y, z] = this.camera
      const [lon, lat] = [longitude * RADIANS, latitude * RADIANS]
      if (Math.cos(lat) * Math.sin(lon) * x - Math.sin(lat) * y + Math.cos(lat) * Math.cos(lon) * z < 1) return false
    }
    const { clientWidth, clientHeight } = this.map.getContainer()
    const { x, y } = this.map.project([longitude, latitude])
    return x > -60 && y > -60 && x < clientWidth + 60 && y < clientHeight + 60
  }

  /** Um ponto qualquer do mapa que aparece na tela, para a densidade ser igual em todo zoom. */
  private pick() {
    const { clientWidth, clientHeight } = this.map.getContainer()
    for (let attempt = 0; attempt < 8; attempt++) {
      const [x, y] = [Math.random() * clientWidth, Math.random() * clientHeight]
      const { lng, lat } = this.map.unproject([x, y])
      const back = this.map.project([lng, lat])
      // Um ponto do céu volta em outro lugar.
      if (Math.hypot(back.x - x, back.y - y) < 2 && Math.abs(lat) < LIMIT_LATITUDE) return { lng, lat }
    }
    return null
  }

  /** Sem lugar no globo, o risco espera o próximo passo. */
  private birth(index: number, comeback = false) {
    const place = this.pick()
    const { lng, lat } = place ?? { lng: 0, lat: 0 }
    this.longitude[index] = lng
    this.latitude[index] = lat
    // Idade negativa: anda sem aparecer até a sua vez.
    this.age[index] = place && comeback ? -Math.random() * COMEBACK_S : 0
    this.life[index] = place ? LIFE_S.min + Math.random() * LIFE_S.spread : 0
    this.bornZoom[index] = this.map.getZoom()
    const start = index * TRAIL * 2
    for (let at = start; at < start + TRAIL * 2; at += 2) {
      this.trail[at] = lng / 360 + 0.5
      this.trail[at + 1] = mercatorY(Math.max(-85, Math.min(85, lat)))
    }
  }

  private move(index: number, seconds: number, degreesPerPixel: number, height: number) {
    const latitude = this.latitude[index]
    const [east, north] = windAt(this.field, this.longitude[index], latitude)
    const wind = Math.hypot(east, north)
    this.force[index] = strengthOf(wind)
    const degrees = wind > 0 ? (screenSpeed(wind, 1 / degreesPerPixel, height) / wind) * degreesPerPixel * seconds : 0
    this.longitude[index] += (east * degrees) / Math.cos(latitude * RADIANS)
    this.latitude[index] += north * degrees
    this.age[index] += seconds
    if (Math.abs(this.latitude[index]) > LIMIT_LATITUDE) this.life[index] = 0
    const head = (index + 1) * TRAIL * 2 - 2
    this.trail[head] = this.longitude[index] / 360 + 0.5
    this.trail[head + 1] = mercatorY(Math.max(-85, Math.min(85, this.latitude[index])))
  }

  /** O rastro anda uma casa: a ponta fica livre para o próximo trecho. */
  private shift(index: number) {
    const start = index * TRAIL * 2
    this.trail.copyWithin(start, start + 2, start + TRAIL * 2)
  }

  private advance(seconds: number) {
    const wanted = this.wanted()
    for (; this.count < wanted; this.count++) {
      this.birth(this.count)
      // Idades misturadas: senão todos nasceriam e sumiriam juntos.
      this.age[this.count] = Math.random() * this.life[this.count]
    }
    const [scale, zoom] = [this.degreesPerPixel(), this.map.getZoom()]
    const height = this.map.getContainer().clientHeight
    // O rastro anda pelo tempo, e não por quadro: com quadros lentos ele piscaria.
    for (let left = seconds; left > 0; ) {
      const piece = Math.min(left, TRAIL_STEP_S - this.sinceStep)
      left -= piece
      this.sinceStep += piece
      const step = this.sinceStep >= TRAIL_STEP_S - 1e-9
      if (step) this.sinceStep = 0
      for (let index = 0; index < this.count; index++) {
        this.move(index, piece, scale, height)
        if (!step) continue
        const old = this.age[index] >= this.life[index]
        const lost = Math.abs(zoom - this.bornZoom[index]) >= zoomDrift(index)
        if (!old && !lost) this.shift(index)
        else if (index < wanted) this.birth(index, lost)
        // Riscos a mais saem no fim da vida deles, sem sumir de uma vez.
        else this.life[index] = 0
      }
    }
    // Quem saiu da tela renasce nela. Alguns por quadro: perguntar ao mapa por todos de uma vez pesa.
    this.turn = (this.turn + 1) % CHECK_FRAMES
    for (let index = this.turn; index < Math.min(this.count, wanted); index += CHECK_FRAMES)
      if (!this.visible(this.longitude[index], this.latitude[index])) this.birth(index, true)
  }

  private fill(): number {
    const passed = this.sinceStep / TRAIL_STEP_S
    const zoom = this.map.getZoom()
    let at = 0
    for (let index = 0; index < this.count; index++) {
      const strength = Math.min(
        1,
        this.age[index] / FADE_S.in,
        (this.life[index] - this.age[index]) / FADE_S.out,
        (zoomDrift(index) - Math.abs(zoom - this.bornZoom[index])) * 3,
      )
      if (strength <= 0) continue
      const first = index * TRAIL * 2
      const last = first + (TRAIL - 1) * 2
      for (let place = 0; place < TRAIL - 1; place++) {
        const from = first + place * 2
        for (const point of [Math.max(first, from - 2), from, from + 2, Math.min(last, from + 4)]) {
          this.vertices[at++] = this.trail[point]
          this.vertices[at++] = this.trail[point + 1]
        }
        // De 0, na cauda, a 1, na cabeça; desliza entre duas casas para a cauda sumir sem degraus.
        this.vertices[at++] = Math.max(0, (place - passed) / (TRAIL - 1 - passed))
        this.vertices[at++] = Math.max(0, (place + 1 - passed) / (TRAIL - 1 - passed))
        this.vertices[at++] = strength * this.force[index]
      }
    }
    return at / FLOATS
  }

  private measure(gap: number) {
    // Mapa em voo não diz nada sobre a máquina.
    if (!this.map.isMoving()) this.pace.add(gap)
  }

  render(
    gl: WebGL2RenderingContext,
    matrix: number[],
    projection?: unknown,
    toMercator?: number[],
    transition?: number,
    center?: number[],
    ratio?: number,
  ) {
    const globe = projection && toMercator ? multiply(matrix, toMercator) : null
    this.camera = globe && (transition ?? 0) < 0.5 ? cameraOf(globe) : null

    const now = performance.now()
    if (this.lastFrame) this.measure(now - this.lastFrame)
    this.advance(this.lastFrame ? Math.min(0.2, (now - this.lastFrame) / 1000) : 0)
    this.lastFrame = now

    const { program, buffer, array, uniform } = this.resources ?? this.createResources(gl)
    const pieces = this.fill()
    const { clientWidth, clientHeight } = this.map.getContainer()
    const middle = this.map.getCenter()
    gl.useProgram(program)
    gl.bindVertexArray(array)
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, this.vertices, 0, pieces * FLOATS)
    gl.uniformMatrix4fv(uniform('u_mercator'), false, matrix)
    gl.uniformMatrix4fv(uniform('u_globe'), false, globe ?? matrix)
    gl.uniform3fv(uniform('u_camera'), globe ? cameraOf(globe) : [0, 0, 0])
    gl.uniform1f(uniform('u_flat'), globe ? (transition ?? 0) : 1)
    gl.uniform2f(uniform('u_center'), center?.[0] ?? middle.lng / 360 + 0.5, center?.[1] ?? mercatorY(middle.lat))
    gl.uniform1f(uniform('u_ratio'), globe ? (ratio ?? 1) : 1)
    gl.uniform2f(uniform('u_viewport'), clientWidth, clientHeight)
    gl.uniform1f(uniform('u_width'), WIDTH)
    gl.disable(gl.DEPTH_TEST)
    gl.disable(gl.STENCIL_TEST)
    gl.disable(gl.CULL_FACE)
    gl.enable(gl.BLEND)
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, pieces)
    gl.bindVertexArray(null)

    window.clearTimeout(this.timer)
    const { interval } = LEVELS[this.pace.level]
    if (interval <= 16) this.map.triggerRepaint()
    // O quadro sai no próximo sinal da tela: pede um pouco antes.
    else this.timer = window.setTimeout(() => this.map.triggerRepaint(), interval - 10)
  }
}

/** O mundo inteiro pintado pela velocidade, na mesma projeção da imagem da Terra. */
const SPEED_SIZE = 512
function speedImage(field: WindField): string | null {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = SPEED_SIZE
  const context = canvas.getContext('2d')
  if (!context) return null
  const image = context.createImageData(SPEED_SIZE, SPEED_SIZE)
  for (let row = 0, at = 0; row < SPEED_SIZE; row++) {
    const latitude = (2 * Math.atan(Math.exp((0.5 - (row + 0.5) / SPEED_SIZE) * 2 * Math.PI)) - Math.PI / 2) / RADIANS
    for (let column = 0; column < SPEED_SIZE; column++) {
      const speed = Math.hypot(...windAt(field, ((column + 0.5) / SPEED_SIZE) * 360 - 180, latitude))
      const [red, green, blue] = speedColor(speed)
      image.data[at++] = red
      image.data[at++] = green
      image.data[at++] = blue
      image.data[at++] = 255 * speedCover(speed)
    }
  }
  context.putImageData(image, 0, 0)
  return canvas.toDataURL()
}

const layers = new WeakMap<MapboxMap, WindLayer>()

/** Mostra, troca ou (com ``null``) tira o vento. */
export function showWind(map: MapboxMap, field: WindField | null) {
  const current = layers.get(map)
  if (current && field) {
    if (current.field === field) return
    current.update(field)
    const url = speedImage(field)
    if (url) (map.getSource(SPEED) as ImageSource | undefined)?.updateImage({ url })
    return
  }
  if (current) {
    map.removeLayer(LAYER)
    if (map.getLayer(SPEED)) {
      map.removeLayer(SPEED)
      map.removeSource(SPEED)
    }
    map.removeLayer(CREDIT)
    map.removeSource(CREDIT)
    layers.delete(map)
  }
  if (!field) return
  const layer = new WindLayer(map, field)
  layers.set(map, layer)
  // Embaixo dos nomes, e portanto também das trajetórias e das detecções.
  map.addLayer(layer, map.getStyle()?.layers.find(({ type }) => type === 'symbol')?.id ?? 'hotspots-glow')
  const url = speedImage(field)
  if (url) {
    const edge = 85.0511
    map.addSource(SPEED, { type: 'image', url, coordinates: [[-180, edge], [180, edge], [180, -edge], [-180, -edge]] })
    // Embaixo das fronteiras, e leve: o assunto do globo são as detecções.
    const borders = map.getStyle()?.layers.find(({ id }) => /^(tunnel|road|admin)-/.test(id))?.id ?? LAYER
    map.addLayer({ id: SPEED, type: 'raster', source: SPEED, paint: { 'raster-opacity': 0.6, 'raster-fade-duration': 0 } }, borders)
  }
  // O Mapbox só credita fontes em uso: esta é vazia e existe pelo crédito.
  map.addSource(CREDIT, {
    type: 'geojson',
    data: { type: 'FeatureCollection', features: [] },
    attribution:
      '<a href="https://registry.opendata.aws/noaa-gfs-bdp-pds/" target="_blank" rel="noopener noreferrer">NOAA GFS</a>',
  })
  map.addLayer({ id: CREDIT, type: 'circle', source: CREDIT })
}

export function stopWind(map: MapboxMap) {
  layers.get(map)?.stop()
}
