"""Configuração do adaptador. Nada de URL vinda da requisição: allowlist fixa."""
from __future__ import annotations

SIPAM_BASE_URL = "https://panorama.sipam.gov.br/painel-do-fogo/api"

# Só estas rotas podem ser chamadas pelo adaptador.
DETECTION_PATHS = ("/v1/focos/censipam", "/v1/focos/firms", "/v1/focos/goes")
DEFAULT_DETECTION_PATH = "/v1/focos/censipam"

# A fonte SIPAM pode levar mais de um minuto no handshake TLS; cortar cedo demais devolve 503.
FETCH_TIMEOUT_SECONDS = 120.0
CACHE_TTL_SECONDS = 300

DEFAULT_HOURS = 12
MIN_HOURS = 1
MAX_HOURS = 72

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
