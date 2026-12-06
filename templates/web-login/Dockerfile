FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv

COPY requirements.txt requirements-extra.tx[t] ./
ARG PIP_INDEX_URL=https://pypi.org/simple
ARG PIP_TRUSTED_HOST=
RUN pip install --no-cache-dir --require-hashes -r requirements.txt \
 && if [ -f requirements-extra.txt ]; then \
      pip install --no-cache-dir --require-hashes -r requirements-extra.txt; \
    fi

COPY app ./app

# El volumen con nombre hereda propietario y permisos de /data de la imagen:
# sin esto quedaría root y la app (uid 10001) no podría escribir la base.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app \
 && mkdir /data && chown 10001:10001 /data
USER 10001

EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
