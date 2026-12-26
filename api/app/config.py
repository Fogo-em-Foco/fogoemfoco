"""Configuração do adaptador. Nada de URL vinda da requisição: allowlist fixa."""
from __future__ import annotations

# NASA FIRMS (DEC-022): só esta rota e estes produtos VIIRS de 375 m.
FIRMS_BASE_URL = "https://firms.modaps.eosdis.nasa.gov"
FIRMS_SOURCES = ("VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT")
FIRMS_TIMEOUT_SECONDS = 60.0
# "Invalid day range. Expects [1..5]." (resposta da API em 2026-12-22)
FIRMS_MAX_DAY_RANGE = 5
# Prazo total; o timeout do httpx vale por leitura.
FIRMS_DEADLINE_SECONDS = 90.0
# Medido em 2026-12-22: nenhuma linha inválida em 183 mil. Mais de 1% é mudança de
# formato; até 10 linhas, só se forem a maioria (logo após 00:00 UTC há poucas linhas).
FIRMS_MAX_INVALID_SHARE = 0.01
FIRMS_INVALID_TOLERANCE = 10
# Trajetórias (V3, fase 4): só esta rota do CelesTrak e estes dois satélites (número NORAD).
CELESTRAK_URL = "https://celestrak.org/NORAD/elements/gp.php"
CELESTRAK_TIMEOUT_SECONDS = 15.0
SATELLITES = {"N20": 43013, "N21": 54234}
# O CelesTrak pede para não baixar a mesma órbita repetidamente; ela muda poucas vezes por dia.
ORBIT_TTL_SECONDS = 6 * 3600
ORBIT_MAX_AGE_DAYS = 14
CDN_TRACKS = "public, s-maxage=21600, stale-while-revalidate=86400, stale-if-error=86400"
# Vento (V3, fase 5): só este depósito público da NOAA, com as rodadas do modelo GFS.
GFS_URL = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
GFS_TIMEOUT_SECONDS = 8.0
GFS_DEADLINE_SECONDS = 20.0
GFS_MAX_BYTES = 4_000_000
# Há uma rodada a cada 6 h; medido em 2026-12-23, os arquivos saem de 3h30 a 3h50 depois.
GFS_PUBLISH_DELAY_HOURS = 4
GFS_RUNS_TRIED = 3
# Num dia passado, um horário só, escrito na tela (decisão do autor, DEC-029).
WIND_PAST_HOUR = 12
# O vento de uma hora não muda mais; o prazo só libera a memória.
WIND_TTL_SECONDS = 24 * 3600
CDN_WIND_NOW = "public, s-maxage=3600"
CDN_WIND_PAST = "public, s-maxage=604800, stale-while-revalidate=2592000"
# Previsão (V4): uma previsão guardada não muda; a que falta pode sair a qualquer momento.
CDN_FORECAST = "public, s-maxage=86400, stale-while-revalidate=604800"
CDN_FORECAST_MISSING = "public, s-maxage=60"
CACHE_TTL_SECONDS = 600
# Cópia dos dias passados na rede da Vercel, por região. O dia que o job diário ainda pode
# recalcular, ou que veio direto da FIRMS, vale pouco; o já fechado e guardado, um dia.
# Vencido o prazo, a cópia ainda serve enquanto a Vercel busca a nova.
CDN_RECENT_DAY = "public, s-maxage=600, stale-while-revalidate=3600"
CDN_SETTLED_DAY = "public, s-maxage=86400, stale-while-revalidate=604800"
# Uma falha vale por pouco tempo: quem esperava não repete a consulta em fila.
FAILURE_TTL_SECONDS = 30

# Acima de 24 h a resposta mundial chega perto do limite de 4,5 MB da Vercel.
DEFAULT_HOURS = 24
MIN_HOURS = 1
MAX_HOURS = 24
# Hoje e os 29 dias UTC anteriores.
FOCOS_MAX_DAYS = 30

USER_AGENT = "Fogo-em-Foco/0.1 (portfolio; contato via GitHub)"

DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4173")

DB_CONNECT_TIMEOUT_SECONDS = 5

# Coleta diária global (V3, Fase 2), por dia UTC.
RAW_RETENTION_DAYS = 35
# O job recalcula D-1, D-2 e D-3: a fonte pode receber dados atrasados.
CRON_LOOKBACK_DAYS = 3
# Um total só substitui o guardado se nenhum satélite cair abaixo desta fração dele:
# dados atrasados somam, então uma queda grande é resposta incompleta da fonte.
KEEP_STORED_BELOW = 0.9
# Dias que faltam no banco, por execução, além dos três acima.
CRON_MAX_RECOVERED_DAYS = 4
# Depois disto não começa outro dia. Com o prazo da FIRMS (90 s) e os do banco abaixo,
# o pior caso cabe no maxDuration de 300 s da função na Vercel.
CRON_BUDGET_SECONDS = 130.0
# Refazer respostas prontas de versão antiga: depois disto não começa outra. Cada uma leva poucos
# segundos, e o pior caso (ler, montar e gravar) ainda cabe nos 300 s.
CRON_REBUILD_BUDGET_SECONDS = 200.0
DB_OPERATION_TIMEOUT_SECONDS = 20.0
# Leitura de um dia com alguém esperando na tela: passado isto, a FIRMS responde mais rápido.
DB_READ_TIMEOUT_SECONDS = 6.0
