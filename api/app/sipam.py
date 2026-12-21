"""Cliente da API SIPAM/CENSIPAM. Fonte única de detecções (DEC-004)."""
from __future__ import annotations

import httpx

from .config import (
    DEFAULT_DETECTION_PATH,
    DETECTION_PATHS,
    FETCH_TIMEOUT_SECONDS,
    SIPAM_BASE_URL,
    USER_AGENT,
)


class SipamError(RuntimeError):
    """Falha ao falar com a fonte."""


class SipamNotFound(SipamError):
    """A fonte respondeu 404: nenhum foco no período ou dia fora da janela guardada.

    Só é lançada com ``strict_404=True``; o painel ao vivo trata 404 como lista vazia.
    """


async def fetch_detections(
    *,
    hours: int | None = None,
    date: str | None = None,
    path: str = DEFAULT_DETECTION_PATH,
    strict_404: bool = False,
    timeout: float = FETCH_TIMEOUT_SECONDS,
) -> list[dict]:
    """Busca detecções numa janela limitada.

    Por padrão, 404 da fonte vira lista vazia ("nenhum foco"). O histórico diário
    passa ``strict_404=True`` porque lá 404 também pode ser "dia fora da janela".
    """
    if path not in DETECTION_PATHS:
        raise SipamError(f"rota não permitida: {path}")

    params: dict[str, str | int] = {}
    if date:
        params["data"] = date
    elif hours:
        params["horas"] = hours

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}

    async with httpx.AsyncClient(
        base_url=SIPAM_BASE_URL,
        timeout=timeout,
        headers=headers,
        follow_redirects=False,
    ) as client:
        try:
            response = await client.get(path, params=params)
        except httpx.TimeoutException as exc:
            raise SipamError("tempo esgotado ao consultar a fonte") from exc
        except httpx.HTTPError as exc:
            raise SipamError(f"falha de rede ao consultar a fonte: {exc.__class__.__name__}") from exc

    if response.status_code == 404:
        if strict_404:
            raise SipamNotFound("a fonte respondeu 404")
        return []
    if response.status_code >= 400:
        raise SipamError(f"a fonte respondeu {response.status_code}")

    try:
        payload = response.json()
    except ValueError as exc:
        raise SipamError("a fonte devolveu algo que não é JSON") from exc

    if not isinstance(payload, list):
        raise SipamError("formato inesperado: esperava uma lista de detecções")
    return payload
