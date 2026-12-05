FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app

COPY core/pyproject.toml ./pyproject.toml
COPY core/src ./src
COPY core/alembic.ini ./alembic.ini
COPY core/alembic ./alembic
# Plantillas de apps: eos-core las lee para proponer manifiestos (no las ejecuta).
COPY templates /opt/eos/templates
RUN pip install --no-cache-dir .

RUN groupadd --system --gid 10001 eos \
    && useradd --system --uid 10001 --gid eos --no-create-home eos \
    && mkdir -p /workspace /var/lib/eos/audit \
    && chown -R eos:eos /workspace /var/lib/eos
USER eos

EXPOSE 8000
CMD ["uvicorn", "eos_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
