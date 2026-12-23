// Todo texto visível mora aqui. ``pt`` é tipado por ``en``: faltou um texto, o build falha.
// Valores já chegam formatados (ver format.ts).
const en = {
  pageTitle: 'Fogo em Foco · Heat detections worldwide',
  description: 'Satellite heat detections worldwide',

  loading: 'Loading detections…',
  totalSuffix: (hours: number) => `detections in the last ${hours} hours`,
  // A idade da detecção mais recente, não a hora em que a página carregou.
  lastUpdated: (age: string) => `Last updated ${age} ago`,
  underOneMinute: 'less than 1 minute',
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
  factMaxPower: (hours: number) => ({
    text: `is the highest power in the last ${hours} hours`,
    note: 'Power is the energy released every second. The value is for the moment the satellite passed over.',
  }),
  factWeakest: (limit: number) => ({
    text: 'of detections are in the weakest band',
    note: `These are the yellow dots in the legend, below ${limit}\u00a0MW.`,
  }),
  factNight: {
    text: 'of detections were made at night',
    note: 'The satellite detects heat, so it does not need sunlight.',
  },
  factMedian: {
    text: 'is the middle power value',
    note: 'Half of the detections are at or below this value, and the other half are at or above it.',
  },
  factStrongest: (limit: number) => ({
    text: 'detections are in the strongest band',
    note: `These are the dark red dots in the legend, from ${limit}\u00a0MW up.`,
  }),
  factPosition: (position: number, total: number) => `${position} of ${total}`,
  factPerMinute: (minutes: string, hours: number) => ({
    text: 'detections per minute, on average',
    note: `This is the total divided by the ${minutes} minutes of the last ${hours} hours. In practice they arrive in groups, as the satellites pass over.`,
  }),
  factSatellites: (n21: string) => ({
    text: 'detections came from the NOAA-20 satellite',
    note: `NOAA-21 made ${n21}. Both can record the same heat, so the same hot spot may count more than once.`,
  }),
  factConfidence: {
    text: 'of detections have high confidence',
    note: 'Confidence describes the quality of the satellite reading. It does not confirm a fire.',
  },
  factSouth: {
    text: 'of detections are south of the Equator',
    note: 'The Equator is the line that divides the Earth into north and south. The rest are to the north.',
  },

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
  detailBack: 'Back to default view',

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
  lastUpdated: (age) => `Atualizado pela última vez há ${age}`,
  underOneMinute: 'menos de 1 minuto',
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
  factMaxPower: (hours) => ({
    text: `é a maior potência das últimas ${hours} horas`,
    note: 'Potência é a energia emitida a cada segundo. O valor vale para o momento em que o satélite passou.',
  }),
  factWeakest: (limit) => ({
    text: 'das detecções estão na faixa mais fraca',
    note: `São os pontos amarelos da legenda, com menos de ${limit}\u00a0MW.`,
  }),
  factNight: {
    text: 'das detecções foram feitas à noite',
    note: 'O satélite percebe o calor, então não precisa da luz do sol.',
  },
  factMedian: {
    text: 'é o valor do meio entre as potências',
    note: 'Metade das detecções tem esse valor ou menos, e a outra metade tem esse valor ou mais.',
  },
  factStrongest: (limit) => ({
    text: 'detecções estão na faixa mais forte',
    note: `São os pontos vermelho-escuros da legenda, a partir de ${limit}\u00a0MW.`,
  }),
  factPosition: (position, total) => `${position} de ${total}`,
  factPerMinute: (minutes, hours) => ({
    text: 'detecções por minuto, em média',
    note: `É o total dividido pelos ${minutes} minutos das últimas ${hours} horas. Na prática, elas chegam em grupos, quando os satélites passam.`,
  }),
  factSatellites: (n21) => ({
    text: 'detecções vieram do satélite NOAA-20',
    note: `O NOAA-21 fez ${n21}. Os dois podem registrar o mesmo calor, então o mesmo ponto quente pode contar mais de uma vez.`,
  }),
  factConfidence: {
    text: 'das detecções têm confiança alta',
    note: 'A confiança descreve a qualidade da leitura do satélite. Ela não confirma um incêndio.',
  },
  factSouth: {
    text: 'das detecções estão ao sul do Equador',
    note: 'O Equador é a linha que divide a Terra em norte e sul. As demais estão ao norte.',
  },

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
  detailBack: 'Voltar à visão padrão',

  openPanel: 'Abrir painel',
  closePanel: 'Fechar painel',
  chooseLanguage: 'Escolher idioma',
  projectGithub: 'GitHub do projeto',
  authorLinkedin: 'LinkedIn de Pedro',
}

export const STRINGS = { en, pt }
export type Language = keyof typeof STRINGS
