# Fase 1: base reproducible y chat local

## Alcance

Esta fase entrega una API FastAPI, una interfaz web Next.js, almacenamiento
PostgreSQL y chat con inferencia local a través de Ollama, orquestados por Docker
Compose y Traefik. Las conversaciones se guardan en PostgreSQL y el historial
reciente se envía al modelo en cada turno. Alembic gestiona el esquema.

Redis, agentes con herramientas, ejecución de tareas, autenticación, WebSocket,
integración con el clúster, escalado y despliegue de aplicaciones pertenecen a
fases posteriores; no se presentan aquí como capacidades ya implementadas.

## Arranque

Requisitos: Docker Engine con el complemento Compose v2.20 o posterior y conexión a Internet
para descargar imágenes y el modelo inicial.

```sh
docker compose up -d --build
```

La primera ejecución descarga `qwen2.5:1.5b` y puede tardar según la conexión.
La interfaz queda en <http://localhost:8080>; la API y su documentación están
disponibles en `/docs`. Los datos sobreviven a la recreación de contenedores en
los volúmenes `postgres_data` y `ollama_data`. No elimines esos volúmenes para
actualizar la aplicación.

Para ajustar el despliegue, copia `deploy/compose/.env.example` a
`deploy/compose/.env` y cambia `POSTGRES_PASSWORD` por una contraseña aleatoria
hexadecimal antes de publicar el servicio; así se evitan caracteres que requieran
escape en la URL de conexión.
El puerto se limita a loopback por defecto; la fase 1 no implementa autenticación,
por lo que no se debe cambiar `EOS_BIND_ADDRESS` para exponerlo a una red no
confiable.

```sh
docker compose -f deploy/compose/docker-compose.yml ps
docker compose -f deploy/compose/docker-compose.yml logs -f api ollama-init
```

El `compose.yaml` de la raíz incluye la configuración mantenida en
`deploy/compose/docker-compose.yml`; el archivo explícito sigue disponible para
instalaciones que no admitan `include`.

## Diseño y límites

- Traefik enruta `/api` y `/docs` a FastAPI y el resto a Next.js. Se usa el
  proveedor de archivos; Traefik no necesita acceso al socket de Docker.
- FastAPI valida las peticiones con Pydantic, llama al endpoint local de Ollama y
  almacena pares de mensajes solo cuando el modelo responde correctamente.
- El historial conserva cada mensaje y envía al modelo hasta los últimos 20
  mensajes (configurable con `EOS_CHAT_CONTEXT_MESSAGES`).
- Las migraciones Alembic se ejecutan antes de iniciar Uvicorn. PostgreSQL y los
  modelos de Ollama viven en volúmenes nombrados.
- Los límites Compose reservan hasta 1.63 GiB combinados para el plano API/UI,
  Traefik y PostgreSQL. Ollama dispone de un límite separado de 2 GiB para el
  modelo cuantizado y descarga el modelo de memoria tras cinco minutos de
  inactividad. Son límites máximos, no una medición de memoria en reposo; hay
  que medir el consumo real en el NAS antes de afirmar el cumplimiento del
  objetivo de 3 GB.
- No se incluye TLS ni autenticación en esta fase: el acceso se limita al equipo
  local. La configuración de TLS y el control de acceso deben implementarse
  antes de habilitar acceso remoto.

## Desarrollo y comprobaciones

```sh
python3.12 -m pip install -e "core[dev]"
cd core
ruff check .
ruff format --check .
mypy src/eos_api
pytest
cd ../ui
npm ci
npm run typecheck
npm run build
```

Las pruebas de API usan SQLite temporal y un transporte simulado de Ollama; no
descargan modelos ni requieren Docker. La CI verifica lint, formato, tipos,
pruebas, build del panel y configuración/build de las imágenes Compose.

## Despliegue en Portainer (NAS ASUSTOR)

La configuración de Traefik va embebida en `deploy/compose/docker-compose.yml`
(`configs` con `content`), así que el stack no depende de montar archivos del
repositorio y puede desplegarse desde Portainer como stack de repositorio Git:

1. *Stacks → Add stack → Repository*, URL `https://github.com/SKINFACTORY/EOS-SKINFACTORY`,
   referencia `refs/heads/main` y ruta `deploy/compose/docker-compose.yml`.
2. Variables de entorno: `POSTGRES_PASSWORD` (hexadecimal aleatoria),
   `EOS_BIND_ADDRESS` y `EOS_HTTP_PORT` si 8080 está ocupado.
3. Desplegar. La primera vez se construyen las imágenes `api` y `ui` y se
   descarga el modelo de Ollama, por lo que tarda varios minutos.
