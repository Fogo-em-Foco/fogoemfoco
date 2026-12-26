// Todo texto visível mora aqui. ``pt`` é tipado por ``en``: faltou um texto, o build falha.
// Valores já chegam formatados (ver format.ts).
const en = {
  siteName: 'FIRE IN FOCUS',
  pageTitle: 'Fire in Focus · Satellite heat detections on a 3D globe',
  description: 'Satellite heat detections worldwide',

  menu: 'Menu',
  panels: {
    day: 'Detections of the day',
    satellites: 'Satellites',
    wind: 'Wind',
    facts: 'Facts',
    countries: 'Countries',
    forecast: 'Forecast',
    sources: 'Data sources',
  },
  sources: [
    ['Detections', [['NASA FIRMS', 'https://firms.modaps.eosdis.nasa.gov/']]],
    ['Orbits', [['CelesTrak', 'https://celestrak.org/']]],
    ['Wind', [['NOAA GFS', 'https://registry.opendata.aws/noaa-gfs-bdp-pds/']]],
    ['Map', [['Mapbox', 'https://www.mapbox.com/about/maps/'], ['OpenStreetMap', 'https://www.openstreetmap.org/copyright']]],
    ['Earth images', [['NASA', 'https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry']]],
    ['Countries', [['Natural Earth', 'https://www.naturalearthdata.com/']]],
  ] as [string, [string, string][]][],

  // As datas são dias UTC, já formatados.
  loading: (day: string) => `Loading ${day}…`,
  totalToday: (day: string) => `detections today, ${day} (UTC)`,
  totalOnDay: (day: string) => `detections on ${day} (UTC)`,
  // A idade da detecção mais recente, não a hora em que a página carregou.
  lastUpdated: (age: string) => `Last updated ${age} ago`,
  underOneMinute: 'less than 1 minute',
  emptyToday: 'No detections today so far. The day starts at 00:00 UTC (21:00 GMT-3).',
  emptyDay: (day: string) => `No data for ${day}.`,
  invalidTitle: 'Invalid date.',
  invalid: 'Use the DDMMYYYY format, such as 20122026.',
  outOfRangeTitle: 'Date unavailable.',
  outOfRange: (previous: number) => `The site shows today and the previous ${previous} days.`,
  viewToday: 'View today',
  viewYesterday: 'View yesterday',
  staleTitle: 'Delayed data:',
  stale: (hours: number) => `no new detections for more than ${hours} hours.`,
  refreshFailedTitle: 'The last update failed.',
  refreshFailed: (when: string) => `Showing data loaded on ${when}.`,
  unavailableTitle: 'Data unavailable right now.',
  unavailable: 'Could not load data from NASA FIRMS. Retrying every 10 minutes.',
  retry: 'Try again',

  globeLabel: 'Globe showing heat detections worldwide',
  mapLabel: 'Map',
  mapCreditsToggle: 'Toggle attribution',
  mapLogo: 'Mapbox homepage',
  globeLoading: 'Loading the globe…',
  globeUnavailable: 'The globe is unavailable right now.',
  about: [
    'See satellite heat detections from around the world on a 3D globe, day by day, with data from NASA.',
    'Each dot marks heat detected by a satellite on the chosen day. It does not confirm a fire.',
    'You can also go back up to 29 days and see the wind, the satellite tracks and the countries with the most detections.',
    'To see the globe, use a browser with WebGL, such as a current version of Chrome, Firefox or Safari.',
  ],
  totalsBeside: 'The totals are still in the side panel.',
  totalsInPanel: 'The totals are still in the panel.',

  showSpots: 'Show dots on the globe',
  legendTitle: 'Fire radiative power (FRP, MW)',
  legendNote: 'Energy at the time of detection, not size or severity.',

  tracksTitle: 'Satellite tracks',
  tracksToday: 'Last orbit of each satellite. Calculated, approximate position.',
  tracksDay: 'Each satellite’s orbits that day. Calculated, approximate position.',
  tracksLoading: 'Loading tracks…',
  tracksUnavailable: 'Tracks unavailable right now.',

  // Vento de um modelo: nunca "tempo real". O horário é o do arquivo, já formatado.
  windTitle: 'Wind',
  windNote:
    'The streaks show where the wind is blowing, 10\u00a0m above the ground. The faster they move, the stronger the wind.',
  windSpeed: 'Wind speed',
  windSpeedFrom: '15 km/h',
  windSpeedTo: '50 km/h or more',
  windNoColor: 'No color: wind below 15 km/h.',
  windToday: (time: string) => `NOAA forecast for ${time}.`,
  windDay: (time: string) => `NOAA estimate for ${time}.`,
  windLoading: 'Loading wind…',
  windUnavailable: 'Wind unavailable.',
  windAndWeather: 'Wind and weather',

  // Previsão experimental de detecções: nunca de incêndio nem de risco.
  forecastTitle: 'Forecast (experimental)',
  forecastDays: 'Forecast day',
  forecastTomorrow: (day: string) => `Tomorrow, ${day}`,
  forecastChanceTomorrow: (day: string) => `Chance of the satellites detecting heat tomorrow, ${day} (UTC).`,
  forecastChance: (day: string) => `Chance of the satellites detecting heat on ${day} (UTC).`,
  // Detecções de 2024-12-21 a 2026-12-20: 74.060.734 (DEC-044).
  forecastBasis: [
    'Estimate made by a model trained on',
    'more than 74 million',
    'satellite and weather data points: heat, temperature, humidity, wind, rain and clouds, over a 2-year period.',
  ],
  forecastWeather: (when: string) => `Weather: NOAA, forecast from ${when}.`,
  forecastSpots: 'With the forecast on, the detection dots hide from afar and come back when you zoom in.',
  forecastNotFire: 'It does not indicate a fire or fire risk. Areas without color: less than 10%.',
  forecastLoading: 'Loading forecast…',
  forecastLater: 'The forecast for this day is out by 08:00 UTC (05:00 GMT-3).',
  forecastNone: 'No forecast for this day.',
  forecastUnavailable: 'Forecast unavailable.',

  motionTitle: 'Reduced motion is on',
  motionText:
    'Your device or browser is set to reduce motion, so the wind will not work properly here. To see it, turn that option off:',
  motionSteps: [
    ['iPhone/iPad', 'Settings > Accessibility > Motion > turn off Reduce Motion.'],
    ['Android', 'Settings > Accessibility > turn off Remove animations.'],
    ['Computer', 'in the system or browser settings, uncheck the reduce motion option.'],
  ],
  motionClose: 'Close notice',

  dayTitle: 'Day',
  today: 'Today',
  chooseDay: 'Choose the day',

  clocksTitle: 'Current time',
  disclaimer: 'A heat detection is not a confirmed fire.',

  factsNoneTodayTitle: 'No facts for today yet.',
  factsNoneToday: "They will appear here when the day's first detections arrive.",
  factsNoneDay: 'No facts for this day.',
  factsLoading: 'Loading facts…',
  factsUnavailable: "Facts will appear once the day's data loads.",
  rankingNote: 'Most detections of the day. It does not show burned area.',
  factCountries: {
    text: 'countries or territories had detections',
    note: 'Close to a border, a detection may be counted in the neighboring country.',
  },
  factStrongestPlace: (power: string) => ({
    text: 'place of the strongest detection of the day',
    note: `It reached ${power} at the moment the satellite passed over.`,
  }),
  factTopFive: {
    text: 'of detections are in five countries or territories',
    note: 'The list is in the Countries panel.',
  },
  factTropics: {
    text: 'of detections are between the tropics',
    note: 'This is the belt around the Equator, between the tropics of Cancer and Capricorn.',
  },
  factWest: {
    text: 'of detections are west of Greenwich',
    note: 'Greenwich is the line that divides the Earth into east and west. The rest are to the east.',
  },
  factNorth: (place: string | null) => ({
    text: 'is the latitude of the northernmost detection',
    note: place ? `Nearest country or territory: ${place}.` : 'It is outside the countries on the simplified map we use: at sea or on a small island.',
  }),
  factSouthernmost: (place: string | null) => ({
    text: 'is the latitude of the southernmost detection',
    note: place ? `Nearest country or territory: ${place}.` : 'It is outside the countries on the simplified map we use: at sea or on a small island.',
  }),
  factBusiestHour: (total: string, hour: string) => ({
    text: 'is the hour with the most detections',
    note: `There were ${total} between ${hour}:00 and ${hour}:59. This depends on where the satellites passed.`,
  }),
  factTimes: (times: string) => `${times} times`,
  factRatio: (power: string) => ({
    text: 'the middle power value: that is the strongest detection',
    note: `This is a rounded number. The strongest had ${power}.`,
  }),
  factSquare: (place: string | null) => ({
    text: 'detections in the busiest square of the map',
    note: `Each square is 1 degree wide, about 110 km at the Equator.${place ? ` Country or territory with the most of them: ${place}.` : ''}`,
  }),
  factOutside: {
    text: 'detections outside the countries on our map',
    note: 'The map is simplified. They are at sea or on small islands that it does not show.',
  },
  factPrevious: 'Previous fact',
  factNext: 'Next fact',
  factMaxPower: {
    text: 'is the highest power of the day',
    note: 'Power is the energy released every second. The value is for the moment the satellite passed over.',
  },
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
  factPerMinute: (minutes: string, soFar: boolean) => ({
    text: 'detections per minute, on average',
    note: `This is the total divided by the ${minutes} minutes of the day${soFar ? ' so far' : ''}. In practice they arrive in groups, as the satellites pass over.`,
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

  lightTheme: 'Light theme',
  darkTheme: 'Dark theme',
  chooseLanguage: 'Choose language',
  projectGithub: 'Project GitHub',
  authorLinkedin: "Pedro's LinkedIn",
}

export type Strings = typeof en

const pt: Strings = {
  siteName: 'FOGO EM FOCO',
  pageTitle: 'Fogo em Foco · Focos de calor no mundo em um globo 3D',
  description: 'Detecções de calor por satélite no mundo',

  menu: 'Menu',
  panels: {
    day: 'Detecções do dia',
    satellites: 'Satélites',
    wind: 'Vento',
    facts: 'Curiosidades',
    countries: 'Países',
    forecast: 'Previsão',
    sources: 'Fontes dos dados',
  },
  sources: [
    ['Detecções', [['NASA FIRMS', 'https://firms.modaps.eosdis.nasa.gov/']]],
    ['Órbitas', [['CelesTrak', 'https://celestrak.org/']]],
    ['Vento', [['NOAA GFS', 'https://registry.opendata.aws/noaa-gfs-bdp-pds/']]],
    ['Mapa', [['Mapbox', 'https://www.mapbox.com/about/maps/'], ['OpenStreetMap', 'https://www.openstreetmap.org/copyright']]],
    ['Imagens da Terra', [['NASA', 'https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry']]],
    ['Países', [['Natural Earth', 'https://www.naturalearthdata.com/']]],
  ],

  loading: (day) => `Carregando ${day}…`,
  totalToday: (day) => `detecções hoje, ${day} (UTC)`,
  totalOnDay: (day) => `detecções em ${day} (UTC)`,
  lastUpdated: (age) => `Atualizado pela última vez há ${age}`,
  underOneMinute: 'menos de 1 minuto',
  emptyToday: 'Nenhuma detecção hoje até agora. O dia começa às 00:00 UTC (21:00 GMT-3).',
  emptyDay: (day) => `Sem dados para ${day}.`,
  invalidTitle: 'Data inválida.',
  invalid: 'Use o formato DDMMAAAA, como 20122026.',
  outOfRangeTitle: 'Data indisponível.',
  outOfRange: (previous) => `O site mostra hoje e os ${previous} dias anteriores.`,
  viewToday: 'Ver hoje',
  viewYesterday: 'Ver ontem',
  staleTitle: 'Dados atrasados:',
  stale: (hours) => `sem detecções novas há mais de ${hours} horas.`,
  refreshFailedTitle: 'A última atualização falhou.',
  refreshFailed: (when) => `Mostrando os dados carregados em ${when}.`,
  unavailableTitle: 'Dados indisponíveis no momento.',
  unavailable: 'Não foi possível carregar os dados da NASA FIRMS. Nova tentativa a cada 10 minutos.',
  retry: 'Tentar de novo',

  globeLabel: 'Globo com detecções de calor no mundo',
  mapLabel: 'Mapa',
  mapCreditsToggle: 'Mostrar ou ocultar créditos',
  mapLogo: 'Página inicial do Mapbox',
  globeLoading: 'Carregando o globo…',
  globeUnavailable: 'O globo não está disponível no momento.',
  about: [
    'Veja em um globo 3D os focos de calor detectados por satélite no mundo todo, dia a dia, com dados da NASA.',
    'Cada ponto marca o calor detectado por um satélite no dia escolhido. Isso não confirma um incêndio.',
    'Também dá para voltar até 29 dias, ver o vento, o caminho dos satélites e os países com mais detecções.',
    'Para ver o globo, use um navegador com WebGL, como as versões atuais do Chrome, Firefox ou Safari.',
  ],
  totalsBeside: 'Os totais continuam ao lado.',
  totalsInPanel: 'Os totais continuam no painel.',

  showSpots: 'Mostrar pontos no globo',
  legendTitle: 'Potência radiativa (FRP, MW)',
  legendNote: 'Energia no momento da detecção, não tamanho nem gravidade.',

  tracksTitle: 'Trajetórias dos satélites',
  tracksToday: 'Última volta de cada satélite. Posição calculada, aproximada.',
  tracksDay: 'Voltas de cada satélite no dia. Posição calculada, aproximada.',
  tracksLoading: 'Carregando trajetórias…',
  tracksUnavailable: 'Trajetórias indisponíveis no momento.',

  windTitle: 'Vento',
  windNote:
    'Os riscos mostram para onde o vento sopra, a 10\u00a0m do chão. Quanto mais rápidos, mais forte é o vento.',
  windSpeed: 'Velocidade do vento',
  windSpeedFrom: '15 km/h',
  windSpeedTo: '50 km/h ou mais',
  windNoColor: 'Sem cor: vento abaixo de 15 km/h.',
  windToday: (time) => `Previsão da NOAA para ${time}.`,
  windDay: (time) => `Estimativa da NOAA para ${time}.`,
  windLoading: 'Carregando vento…',
  windUnavailable: 'Vento indisponível.',
  windAndWeather: 'Vento e clima',

  forecastTitle: 'Previsão (experimental)',
  forecastDays: 'Dia da previsão',
  forecastTomorrow: (day) => `Amanhã, ${day}`,
  forecastChanceTomorrow: (day) => `Chance de os satélites detectarem calor amanhã, ${day} (UTC).`,
  forecastChance: (day) => `Chance de os satélites detectarem calor em ${day} (UTC).`,
  forecastBasis: [
    'Estimativa realizada por um modelo treinado com',
    'mais de 74 milhões',
    'de dados de satélites e de clima: calor, temperatura, umidade, vento, chuva e nuvens, em um intervalo de 2 anos.',
  ],
  forecastWeather: (when) => `Clima: NOAA, previsão de ${when}.`,
  forecastSpots:
    'Com a previsão ligada, os pontos das detecções somem de longe e voltam quando você aproxima o globo.',
  forecastNotFire: 'Não indica incêndio nem risco de fogo. Áreas sem cor: menos de 10%.',
  forecastLoading: 'Carregando previsão…',
  forecastLater: 'A previsão deste dia sai até as 08:00 UTC (05:00 GMT-3).',
  forecastNone: 'Sem previsão para este dia.',
  forecastUnavailable: 'Previsão indisponível.',

  motionTitle: 'Movimento reduzido está ativo',
  motionText:
    'Seu dispositivo ou navegador está com a opção de reduzir movimento ativa, então o vento não vai funcionar corretamente aqui. Para ver o vento, desligue essa opção:',
  motionSteps: [
    ['iPhone/iPad', 'Ajustes > Acessibilidade > Movimento > desligar Reduzir movimento.'],
    ['Android', 'Configurações > Acessibilidade > desativar Remover animações.'],
    ['Computador', 'nas configurações do sistema ou do navegador, desmarque a opção de reduzir movimento.'],
  ],
  motionClose: 'Fechar aviso',

  dayTitle: 'Dia',
  today: 'Hoje',
  chooseDay: 'Escolher o dia',

  clocksTitle: 'Horário atual',
  disclaimer: 'Uma detecção de calor não é um incêndio confirmado.',

  factsNoneTodayTitle: 'Ainda sem curiosidades hoje.',
  factsNoneToday: 'Elas aparecem aqui quando chegarem as primeiras detecções do dia.',
  factsNoneDay: 'Sem curiosidades para este dia.',
  factsLoading: 'Carregando curiosidades…',
  factsUnavailable: 'As curiosidades aparecem quando os dados do dia carregarem.',
  rankingNote: 'Mais detecções no dia. Não mostra a área queimada.',
  factCountries: {
    text: 'países ou territórios tiveram detecções',
    note: 'Perto de uma fronteira, uma detecção pode ser contada no país vizinho.',
  },
  factStrongestPlace: (power) => ({
    text: 'local da detecção mais forte do dia',
    note: `Ela chegou a ${power} no momento em que o satélite passou.`,
  }),
  factTopFive: {
    text: 'das detecções estão em cinco países ou territórios',
    note: 'A lista está no painel Países.',
  },
  factTropics: {
    text: 'das detecções estão entre os trópicos',
    note: 'É a faixa em volta do Equador, entre os trópicos de Câncer e de Capricórnio.',
  },
  factWest: {
    text: 'das detecções estão a oeste de Greenwich',
    note: 'Greenwich é a linha que divide a Terra em leste e oeste. As demais estão a leste.',
  },
  factNorth: (place) => ({
    text: 'é a latitude da detecção mais ao norte',
    note: place ? `País ou território mais próximo: ${place}.` : 'Fica fora dos países do mapa simplificado que usamos: no mar ou numa ilha pequena.',
  }),
  factSouthernmost: (place) => ({
    text: 'é a latitude da detecção mais ao sul',
    note: place ? `País ou território mais próximo: ${place}.` : 'Fica fora dos países do mapa simplificado que usamos: no mar ou numa ilha pequena.',
  }),
  factBusiestHour: (total, hour) => ({
    text: 'é a hora com mais detecções',
    note: `Foram ${total} entre ${hour}:00 e ${hour}:59. Isso depende de onde os satélites passaram.`,
  }),
  factTimes: (times) => `${times} vezes`,
  factRatio: (power) => ({
    text: 'a potência do meio: é a da detecção mais forte',
    note: `O número é arredondado. A mais forte teve ${power}.`,
  }),
  factSquare: (place) => ({
    text: 'detecções no quadrado mais cheio do mapa',
    note: `Cada quadrado tem 1 grau de lado, cerca de 110 km no Equador.${place ? ` País ou território com mais delas: ${place}.` : ''}`,
  }),
  factOutside: {
    text: 'detecções fora dos países do nosso mapa',
    note: 'O mapa é simplificado. Elas estão no mar ou em ilhas pequenas que ele não mostra.',
  },
  factPrevious: 'Curiosidade anterior',
  factNext: 'Próxima curiosidade',
  factMaxPower: {
    text: 'é a maior potência do dia',
    note: 'Potência é a energia emitida a cada segundo. O valor vale para o momento em que o satélite passou.',
  },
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
  factPerMinute: (minutes, soFar) => ({
    text: 'detecções por minuto, em média',
    note: `É o total dividido pelos ${minutes} minutos do dia${soFar ? ' até agora' : ''}. Na prática, elas chegam em grupos, quando os satélites passam.`,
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

  lightTheme: 'Tema claro',
  darkTheme: 'Tema escuro',
  chooseLanguage: 'Escolher idioma',
  projectGithub: 'GitHub do projeto',
  authorLinkedin: 'LinkedIn de Pedro',
}

export const STRINGS = { en, pt }
export type Language = keyof typeof STRINGS
