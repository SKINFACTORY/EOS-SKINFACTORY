# eos-skinfactory

Plataforma EOS de SKIN FACTORY® (PHI AESTHETIC PHARMA SL) para el NAS Asustor AS6810T
(192.168.2.3) y el Mac M1 del fundador. Responde siempre en español.

## Stack
- `core/`: Python 3.13, FastAPI, Pydantic v2, ARQ, Alembic; `mypy --strict`, ruff, pytest.
- `ui/`: Next.js. `templates/`: plantillas de apps (web-login). `deploy/compose/`: Compose.
- Fase 3 (apps generadas): ver `docs/phase-3.md` y `docs/adr/0003-*` (aceptado).

## Comprobaciones (desde `core/`, venv con `source /tmp/venv/bin/activate`)
`ruff check . ../templates && ruff format --check . ../templates`,
`mypy --strict src/eos_api src/eos_core src/eos_deployer src/eos_worker`,
`pytest -q --ignore=tests/test_deployer_docker.py`. Compose: `python3 -m unittest discover -s tests`.
Prueba en vivo: job `apps-live` del CI o `EOS_VERIFY_LIVE=1 sh scripts/verify_phase3.sh`.

## Reglas
Solo `docker-socket-proxy` y `eos-sandbox` montan el socket de Docker. Los volúmenes de
datos de las apps nunca se borran. Traefik no lee subdirectorios: rutas en la raíz del volumen.
- Build: red/espejo vía EOS_BUILD_*; extras con hash en el manifiesto; BD por app en `apps-postgres`.
