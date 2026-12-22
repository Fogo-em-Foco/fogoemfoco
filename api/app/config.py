"""Configuração do adaptador. Nada de URL vinda da requisição: allowlist fixa."""
from __future__ import annotations

SIPAM_BASE_URL = "https://panorama.sipam.gov.br/painel-do-fogo/api"

# Só estas rotas podem ser chamadas pelo adaptador.
DETECTION_PATHS = ("/v1/focos/censipam", "/v1/focos/firms", "/v1/focos/goes")
DEFAULT_DETECTION_PATH = "/v1/focos/censipam"

# A fonte SIPAM pode levar mais de um minuto no handshake TLS; cortar cedo demais devolve 503.
FETCH_TIMEOUT_SECONDS = 120.0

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
CACHE_TTL_SECONDS = 600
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

# Histórico diário (#9). O dia é o civil de São Paulo, o mesmo fuso que a tela usa.
HISTORY_TIME_ZONE = "America/Sao_Paulo"
HISTORY_DEFAULT_DAYS = 30
HISTORY_MAX_DAYS = 365
# O job recalcula D-1, D-2 e D-3: a fonte pode receber dados atrasados.
CRON_LOOKBACK_DAYS = 3
# Por dia, em paralelo; folga para o maxDuration de 300 s da função na Vercel.
CRON_DAY_TIMEOUT_SECONDS = 90.0
DB_CONNECT_TIMEOUT_SECONDS = 5
# Se mais que esta fração dos registros de um dia falhar na validação, o schema da
# fonte provavelmente mudou: o dia não é gravado (evita zeros falsos no histórico).
HISTORY_MAX_INVALID_SHARE = 0.5
