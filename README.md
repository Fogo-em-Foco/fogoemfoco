# Fogo em Foco

Site de observação de focos de calor detectados por satélite no Brasil, sobre um globo interativo.

- Fonte de detecções: API SIPAM/CENSIPAM (única, conforme DEC-004).
- Cartografia: tiles OpenFreeMap com style próprio (`web/public/style.json`).
- Dados reais, filtrados para o Brasil, normalizados pelo adaptador em `api/`.

## Rodar

Dois processos em desenvolvimento:

```bash
cd app/api && uv run uvicorn app.main:app --port 8000
cd app/web && npm run dev      # http://localhost:5173 (proxy /api -> 8000)
```

Ou um processo só, servindo o build:

```bash
cd app/web && npm run build
cd ../api && uv run uvicorn app.main:app --port 8000   # http://127.0.0.1:8000
```

## Testes

```bash
cd app/api && uv run pytest
cd app/web && npm run build   # inclui checagem de tipos
```

## Contrato

`GET /api/focos?hours=24` ou `GET /api/focos?date=2026-12-13`

```json
{
  "meta": { "source": "SIPAM/CENSIPAM", "generatedAt": "...", "lastDetectionAt": "...",
            "totalSource": 7587, "totalBrazil": 5382, "isSample": false },
  "hotspots": [{ "id": 1, "frp": 6.12, "state": "PA", "satellite": "NOAA-21",
                 "confidence": "n", "acquiredAt": "...", "lon": -48.5, "lat": -3.2, "frpBand": 2 }]
}
```

`hours` vai de 1 a 72; `date` é `YYYY-MM-DD` e não pode ser combinado com `hours`. A resposta tem cache de 5 minutos.

## Regras que não mudam sem aprovação

- Chamar só rotas da allowlist em `api/app/config.py`, nunca uma URL recebida na requisição.
- Detecção não é incêndio confirmado; a coordenada é estimativa de pixel.
- Cor e tamanho vêm do FRP (MW), não de "severidade".
- Sem banco, sem fila, sem ingestão agendada na primeira versão.
