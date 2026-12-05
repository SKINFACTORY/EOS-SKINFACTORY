FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app

COPY core/pyproject.toml ./pyproject.toml
COPY core/src ./src
RUN pip install --no-cache-dir .

# Las plantillas se hornean en la imagen: el código que se construye nunca sale de
# la petición, solo de aquí (y su hash va en el manifiesto aprobado).
COPY templates /opt/eos/templates

RUN groupadd --system --gid 10001 eos \
    && useradd --system --uid 10001 --gid eos --no-create-home eos \
    && mkdir -p /etc/eos/app-routes \
    && chown eos:eos /etc/eos/app-routes
USER eos

EXPOSE 8002
CMD ["uvicorn", "eos_deployer.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8002", "--no-server-header"]
