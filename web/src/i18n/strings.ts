// Todo texto visível mora aqui. ``pt`` é tipado por ``en``: faltou um texto, o build falha.
// Valores já chegam formatados (ver format.ts).
const en = {
  pageTitle: 'Fogo em Foco · Heat detections worldwide',
  description: 'Satellite heat detections worldwide',

  loading: 'Loading detections…',
  totalSuffix: (hours: number) => `detections in the last ${hours} hours`,
  latestDetection: (when: string) => `Latest detection: ${when}`,
  empty: (hours: number) => `No detections in the last ${hours} hours`,
  staleTitle: 'Delayed data:',
  stale: (hours: number) => `no new detections for more than ${hours} hours.`,
  refreshFailedTitle: 'The last update failed.',
  refreshFailed: (when: string) => `Showing data loaded on ${when}.`,
  unavailableTitle: 'Data unavailable right now.',
  unavailable: 'Could not load data from NASA FIRMS. Retrying every 10 minutes.',

  globeLabel: 'Globe showing heat detections worldwide',
  mapLabel: 'Map',
  mapCreditsToggle: 'Toggle attribution',
  mapLogo: 'Mapbox homepage',
  globeLoading: 'Loading the globe…',
  globeUnavailable: 'The globe is unavailable right now.',
  globeUnsupported: 'This browser cannot display the 3D globe.',
  totalsBeside: 'The totals are still in the side panel.',
  totalsInPanel: 'The totals are still in the panel.',

  legendTitle: 'Fire radiative power (FRP, MW)',
  legendNote: 'Energy released at the time of detection. It does not indicate size or severity.',

  clocksTitle: 'Current time',
  disclaimer: 'A heat detection is not a confirmed fire.',

  factTitle: 'Data fact',
  factNote: 'changes every 10 seconds',
  factMaxPower: (power: string) => `Highest radiative power: ${power}`,
  factSatellites: (n20: string, n21: string) => `NOAA-20: ${n20} detections · NOAA-21: ${n21}`,
  factNight: (percent: string) => `${percent} of detections were made at night`,

  detailTitle: 'Selected detection',
  detailPower: 'Fire radiative power (FRP)',
  detailSatellite: 'Satellite',
  detailConfidence: 'Confidence',
  confidence: { l: 'Low', n: 'Nominal', h: 'High' },
  detailDayNight: 'Time of day',
  dayNight: { D: 'Day', N: 'Night' },
  detailWhen: 'Detected on',
  detailCoordinates: 'Coordinates',
  detailNote: 'Satellite detection, not a confirmed fire. The coordinates are a pixel estimate.',
  detailClose: 'Close details',

  openPanel: 'Open panel',
  closePanel: 'Close panel',
  chooseLanguage: 'Choose language',
  projectGithub: 'Project GitHub',
  authorLinkedin: "Pedro's LinkedIn",
}

export type Strings = typeof en

const pt: Strings = {
  pageTitle: 'Fogo em Foco · Detecções de calor no mundo',
  description: 'Detecções de calor por satélite no mundo',

  loading: 'Carregando detecções…',
  totalSuffix: (hours) => `detecções nas últimas ${hours} horas`,
  latestDetection: (when) => `Última detecção: ${when}`,
  empty: (hours) => `Nenhuma detecção nas últimas ${hours} horas`,
  staleTitle: 'Dados atrasados:',
  stale: (hours) => `sem detecções novas há mais de ${hours} horas.`,
  refreshFailedTitle: 'A última atualização falhou.',
  refreshFailed: (when) => `Mostrando os dados carregados em ${when}.`,
  unavailableTitle: 'Dados indisponíveis no momento.',
  unavailable: 'Não foi possível carregar os dados da NASA FIRMS. Nova tentativa a cada 10 minutos.',

  globeLabel: 'Globo com detecções de calor no mundo',
  mapLabel: 'Mapa',
  mapCreditsToggle: 'Mostrar ou ocultar créditos',
  mapLogo: 'Página inicial do Mapbox',
  globeLoading: 'Carregando o globo…',
  globeUnavailable: 'O globo não está disponível no momento.',
  globeUnsupported: 'Este navegador não consegue exibir o globo 3D.',
  totalsBeside: 'Os totais continuam ao lado.',
  totalsInPanel: 'Os totais continuam no painel.',

  legendTitle: 'Potência radiativa (FRP, MW)',
  legendNote: 'Energia emitida no momento da detecção. Não indica tamanho nem gravidade.',

  clocksTitle: 'Horário atual',
  disclaimer: 'Uma detecção de calor não é um incêndio confirmado.',

  factTitle: 'Curiosidade dos dados',
  factNote: 'muda a cada 10 segundos',
  factMaxPower: (power) => `Maior potência radiativa: ${power}`,
  factSatellites: (n20, n21) => `NOAA-20: ${n20} detecções · NOAA-21: ${n21}`,
  factNight: (percent) => `${percent} das detecções foram feitas à noite`,

  detailTitle: 'Detecção selecionada',
  detailPower: 'Potência radiativa (FRP)',
  detailSatellite: 'Satélite',
  detailConfidence: 'Confiança',
  confidence: { l: 'Baixa', n: 'Nominal', h: 'Alta' },
  detailDayNight: 'Período',
  dayNight: { D: 'Dia', N: 'Noite' },
  detailWhen: 'Detectado em',
  detailCoordinates: 'Coordenada',
  detailNote: 'Detecção de satélite, não incêndio confirmado. A coordenada é uma estimativa do pixel.',
  detailClose: 'Fechar detalhes',

  openPanel: 'Abrir painel',
  closePanel: 'Fechar painel',
  chooseLanguage: 'Escolher idioma',
  projectGithub: 'GitHub do projeto',
  authorLinkedin: 'LinkedIn de Pedro',
}

export const STRINGS = { en, pt }
export type Language = keyof typeof STRINGS
