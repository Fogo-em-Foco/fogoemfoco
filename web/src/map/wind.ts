import type { CustomLayerInterface, Map as MapboxMap } from 'mapbox-gl'
import { windAt, type WindField } from '../data/wind'

/* Riscos que correm na direção do vento. São desenhados dentro do globo, embaixo dos nomes e das
   detecções: não as escondem e não recebem cliques. O movimento é acelerado para ser visível. */

const LAYER = 'wind'
const CREDIT = 'wind-credit'

const TRAIL = 14
const TRAIL_STEP_S = 0.05
/** Pixels por segundo para cada m/s, em qualquer zoom. */
const PIXELS_PER_MS = 6
const LIFE_S = { min: 1.6, spread: 2.4 }
const LIMIT_LATITUDE = 84
// Um risco para esta área de tela, em pixels.
const AREA_PER_STREAK = 620
const STREAKS = { min: 100, max: 1900 }

/** Do melhor para o mais leve: intervalo entre quadros e fração dos riscos. Desce um degrau quando
    a máquina não acompanha. */
const LEVELS = [
  { interval: 16, share: 1 },
  { interval: 33, share: 0.6 },
  { interval: 33, share: 0.35 },
  { interval: 66, share: 0.2 },
]
const FRAMES_MEASURED = 40

const RADIANS = Math.PI / 180
const mercatorY = (latitude: number) => 0.5 - Math.log(Math.tan(Math.PI / 4 + (latitude * RADIANS) / 2)) / (2 * Math.PI)

const VERTEX = `#version 300 es
in vec2 a_from;
in vec2 a_to;
in vec2 a_alpha;
uniform mat4 u_mercator;
uniform mat4 u_globe;
uniform vec3 u_camera;
uniform float u_flat;
uniform vec2 u_center;
uniform float u_ratio;
uniform vec2 u_viewport;
uniform float u_half;
out float v_side;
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

void main() {
  float seenFrom;
  float seenTo;
  vec4 from = place(a_from, seenFrom);
  vec4 to = place(a_to, seenTo);
  bool atEnd = gl_VertexID > 1;
  v_side = (gl_VertexID & 1) == 0 ? -1.0 : 1.0;
  v_alpha = (atEnd ? a_alpha.y : a_alpha.x) * min(seenFrom, seenTo);
  vec2 along = (to.xy / to.w - from.xy / from.w) * u_viewport;
  float size = length(along);
  if (v_alpha <= 0.0 || size <= 0.0 || from.w <= 0.0 || to.w <= 0.0) {
    gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    return;
  }
  vec4 position = atEnd ? to : from;
  vec2 across = vec2(-along.y, along.x) / size;
  position.xy += across * v_side * u_half * 2.0 / u_viewport * position.w;
  gl_Position = vec4(position.xy, 0.0, position.w);
}`

// Miolo claro com borda escura: aparece sobre o oceano, a areia e o gelo.
const FRAGMENT = `#version 300 es
precision highp float;
in float v_side;
in float v_alpha;
uniform float u_half;
out vec4 color;
void main() {
  float distance = abs(v_side) * u_half;
  float core = (1.0 - smoothstep(0.35, 0.95, distance)) * 0.9;
  float edge = (1.0 - smoothstep(1.3, u_half, distance)) * 0.75 * (1.0 - core);
  color = vec4(vec3(0.93, 0.97, 1.0) * core + vec3(0.02, 0.04, 0.1) * edge, core + edge) * v_alpha;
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
  // Quem pede menos movimento ao sistema vê os riscos parados.
  private still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  private level: number
  private count = 0
  private longitude = new Float64Array(STREAKS.max)
  private latitude = new Float64Array(STREAKS.max)
  private age = new Float64Array(STREAKS.max)
  private life = new Float64Array(STREAKS.max)
  private bornZoom = new Float64Array(STREAKS.max)
  private trail = new Float32Array(STREAKS.max * TRAIL * 2)
  private vertices = new Float32Array(STREAKS.max * (TRAIL - 1) * 6)
  private resources: Resources | null = null
  private camera: [number, number, number] | null = null
  private lastFrame = 0
  private sinceStep = 0
  private gaps: number[] = []
  private timer: number | undefined

  constructor(map: MapboxMap, field: WindField) {
    this.map = map
    this.field = field
    // Celular e tablet começam mais leves.
    this.level = window.matchMedia('(pointer: coarse)').matches ? 1 : 0
  }

  onAdd(_: MapboxMap, gl: WebGL2RenderingContext) {
    this.createResources(gl)
    this.map.on('webglcontextrestored', this.restore)
    if (this.still) this.map.on('moveend', this.scatter)
  }

  onRemove(_: MapboxMap, gl: WebGL2RenderingContext) {
    this.stop()
    this.map.off('webglcontextrestored', this.restore)
    this.map.off('moveend', this.scatter)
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
    if (this.still) this.scatter()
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
    ;['a_from', 'a_to', 'a_alpha'].forEach((name, index) => {
      const at = gl.getAttribLocation(program, name)
      gl.enableVertexAttribArray(at)
      gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 24, index * 8)
      gl.vertexAttribDivisor(at, 1)
    })
    gl.bindVertexArray(null)
    this.resources = { program, buffer, array, uniform: (name) => gl.getUniformLocation(program, name) }
    return this.resources
  }

  private wanted(): number {
    const { clientWidth, clientHeight } = this.map.getContainer()
    const full = Math.min(STREAKS.max, (clientWidth * clientHeight) / AREA_PER_STREAK)
    return Math.round(Math.max(STREAKS.min, full * LEVELS[this.level].share))
  }

  /** Graus por segundo para cada m/s: a mesma velocidade na tela em qualquer zoom. */
  private scale(): number {
    const circumference = 512 * 2 ** this.map.getZoom()
    return (PIXELS_PER_MS * 360 * Math.cos(this.map.getCenter().lat * RADIANS)) / circumference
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

  /** Nasce num ponto qualquer da tela, para a densidade ser igual em todo zoom. Fora do globo, espera. */
  private birth(index: number) {
    const { clientWidth, clientHeight } = this.map.getContainer()
    const [x, y] = [Math.random() * clientWidth, Math.random() * clientHeight]
    const { lng, lat } = this.map.unproject([x, y])
    const back = this.map.project([lng, lat])
    const onGlobe = Math.hypot(back.x - x, back.y - y) < 2 && Math.abs(lat) < LIMIT_LATITUDE
    this.longitude[index] = lng
    this.latitude[index] = lat
    this.age[index] = 0
    this.life[index] = onGlobe ? LIFE_S.min + Math.random() * LIFE_S.spread : 0
    this.bornZoom[index] = this.map.getZoom()
    const start = index * TRAIL * 2
    for (let at = start; at < start + TRAIL * 2; at += 2) {
      this.trail[at] = lng / 360 + 0.5
      this.trail[at + 1] = mercatorY(Math.max(-85, Math.min(85, lat)))
    }
  }

  private move(index: number, seconds: number, scale: number) {
    const latitude = this.latitude[index]
    const [east, north] = windAt(this.field, this.longitude[index], latitude)
    this.longitude[index] += (east * scale * seconds) / Math.cos(latitude * RADIANS)
    this.latitude[index] += north * scale * seconds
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
    for (let index = this.count; index < wanted; index++) {
      this.birth(index)
      // Idades misturadas: senão todos nasceriam e sumiriam juntos.
      this.age[index] = Math.random() * this.life[index]
    }
    this.count = wanted
    this.sinceStep += seconds
    const step = this.sinceStep >= TRAIL_STEP_S
    if (step) this.sinceStep %= TRAIL_STEP_S
    const [scale, zoom] = [this.scale(), this.map.getZoom()]
    for (let index = 0; index < wanted; index++) {
      if (step) {
        this.shift(index)
        const gone =
          this.age[index] >= this.life[index] ||
          // Depois de muito zoom, o rastro antigo viraria um traço enorme.
          Math.abs(zoom - this.bornZoom[index]) > 0.7 ||
          !this.visible(this.longitude[index], this.latitude[index])
        if (gone) this.birth(index)
      }
      this.move(index, seconds, scale)
    }
  }

  /** Riscos parados: cada um já com o rastro completo. */
  private scatter = () => {
    this.count = this.wanted()
    this.sinceStep = 0
    const scale = this.scale()
    for (let index = 0; index < this.count; index++) {
      this.birth(index)
      const onGlobe = this.life[index] > 0
      for (let step = 1; step < TRAIL; step++) {
        this.shift(index)
        this.move(index, TRAIL_STEP_S, scale)
      }
      if (onGlobe && this.life[index] > 0) [this.age[index], this.life[index]] = [1, 3]
    }
    this.map.triggerRepaint()
  }

  private fill(): number {
    const passed = this.still ? 0 : this.sinceStep / TRAIL_STEP_S
    let at = 0
    for (let index = 0; index < this.count; index++) {
      const strength = Math.min(1, this.age[index] / 0.4, (this.life[index] - this.age[index]) / 0.5)
      if (strength <= 0) continue
      const start = index * TRAIL * 2
      for (let piece = 0; piece < TRAIL - 1; piece++) {
        const from = start + piece * 2
        // A cauda some aos poucos, sem degraus quando o rastro anda uma casa.
        const fade = (place: number) => strength * Math.max(0, Math.min(1, (place - passed) / (TRAIL - 2)))
        this.vertices[at++] = this.trail[from]
        this.vertices[at++] = this.trail[from + 1]
        this.vertices[at++] = this.trail[from + 2]
        this.vertices[at++] = this.trail[from + 3]
        this.vertices[at++] = fade(piece)
        this.vertices[at++] = fade(piece + 1)
      }
    }
    return at / 6
  }

  private measure(gap: number) {
    // Aba escondida ou mapa em voo não dizem nada sobre a máquina.
    if (gap > 500 || this.map.isMoving()) return
    if (this.gaps.push(gap) < FRAMES_MEASURED) return
    const median = this.gaps.sort((a, b) => a - b)[FRAMES_MEASURED / 2]
    this.gaps = []
    if (median > Math.max(24, LEVELS[this.level].interval * 1.4) && this.level < LEVELS.length - 1) this.level++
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
    if (this.still) {
      if (this.count === 0) this.scatter()
    } else {
      if (this.lastFrame) this.measure(now - this.lastFrame)
      this.advance(this.lastFrame ? Math.min(0.1, (now - this.lastFrame) / 1000) : 0)
      this.lastFrame = now
    }

    const { program, buffer, array, uniform } = this.resources ?? this.createResources(gl)
    const pieces = this.fill()
    const { clientWidth, clientHeight } = this.map.getContainer()
    const middle = this.map.getCenter()
    gl.useProgram(program)
    gl.bindVertexArray(array)
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, this.vertices, 0, pieces * 6)
    gl.uniformMatrix4fv(uniform('u_mercator'), false, matrix)
    gl.uniformMatrix4fv(uniform('u_globe'), false, globe ?? matrix)
    gl.uniform3fv(uniform('u_camera'), globe ? cameraOf(globe) : [0, 0, 0])
    gl.uniform1f(uniform('u_flat'), globe ? (transition ?? 0) : 1)
    gl.uniform2f(uniform('u_center'), center?.[0] ?? middle.lng / 360 + 0.5, center?.[1] ?? mercatorY(middle.lat))
    gl.uniform1f(uniform('u_ratio'), globe ? (ratio ?? 1) : 1)
    gl.uniform2f(uniform('u_viewport'), clientWidth, clientHeight)
    gl.uniform1f(uniform('u_half'), 2.3)
    gl.disable(gl.DEPTH_TEST)
    gl.disable(gl.STENCIL_TEST)
    gl.disable(gl.CULL_FACE)
    gl.enable(gl.BLEND)
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
    gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, pieces)
    gl.bindVertexArray(null)

    if (this.still) return
    window.clearTimeout(this.timer)
    const { interval } = LEVELS[this.level]
    if (interval <= 16) this.map.triggerRepaint()
    // O quadro sai no próximo sinal da tela: pede um pouco antes.
    else this.timer = window.setTimeout(() => this.map.triggerRepaint(), interval - 10)
  }
}

const layers = new WeakMap<MapboxMap, WindLayer>()

/** Mostra, troca ou (com ``null``) tira o vento. */
export function showWind(map: MapboxMap, field: WindField | null) {
  const current = layers.get(map)
  if (current && field) {
    if (current.field !== field) current.update(field)
    return
  }
  if (current) {
    map.removeLayer(LAYER)
    map.removeLayer(CREDIT)
    map.removeSource(CREDIT)
    layers.delete(map)
  }
  if (!field) return
  const layer = new WindLayer(map, field)
  layers.set(map, layer)
  // Embaixo dos nomes, e portanto também das trajetórias e das detecções.
  map.addLayer(layer, map.getStyle()?.layers.find(({ type }) => type === 'symbol')?.id ?? 'hotspots-glow')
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
