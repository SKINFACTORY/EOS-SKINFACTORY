# Fase 2: cola ARQ y ejecución aislada

## Alcance de este entregable

Compose añade Redis 7 persistente, el consumidor `eos-worker` con ARQ y el
broker interno `eos-sandbox`. El worker valida los trabajos y no monta el
socket Docker. El broker es el único componente con acceso a ese socket y
expone únicamente una operación de ejecución validada; no contiene un agente
de IA ni una interfaz para operaciones Docker arbitrarias.

El sandbox por trabajo usa una imagen fija, `network_mode=none`, usuario
`10001:10001`, raíz de solo lectura, capacidades eliminadas, máximo de 256 MiB,
0.5 CPU y 32 procesos. Solo monta el volumen nombrado `workspace_data` en
`/workspace`. Las operaciones permitidas son leer hasta 64 KiB, crear un
archivo vacío o crear un directorio. No se usa un shell ni se aceptan rutas
absolutas o traversal.

`DELETE_FILE` se clasifica como `DESTRUCTIVE` y `RUN_AS_ROOT` como `PRIVILEGED`,
pero ambas se rechazan. Este entregable no incorpora una API de confirmación
humana ni un productor de trabajos en la API/UI; la cola solo se puede usar
desde componentes internos que se conecten a Redis.

## Persistencia y auditoría

Redis conserva la cola en `redis_data`; los archivos de trabajo se conservan
en `workspace_data` y los eventos JSON Lines se agregan en
`worker_audit_data`. La aplicación solo añade eventos y no ofrece operaciones
de actualización o borrado. Esto es append-only a nivel de aplicación, no una
garantía WORM contra un administrador con acceso al volumen o al daemon Docker.
Cada ejecución registra inicio, resultado, código de salida, argumentos y hash
del resultado; no persiste el contenido leído por el comando.

ARQ tiene `keep_result=0`, `keep_result_forever=False` y `log_results=False`:
no crea resultados consultables en Redis ni registra el valor devuelto por el
job. Redis AOF solo conserva los mensajes y metadatos de cola configurados por
Redis, no el contenido de `Job.result()`. No existe aún un productor que
necesite recuperar `Job.result()`. Tampoco existe la tabla PostgreSQL
`audit_logs` en el esquema actual; por tanto, el resultado definitivo no se
persiste en PostgreSQL en este entregable. Antes de añadir un consumidor que
necesite conservarlo, deberá implementarse y probarse esa persistencia en una
migración PostgreSQL; no se debe reactivar la retención en Redis como sustituto.

Los límites máximos configurados para Traefik, PostgreSQL, Redis, API, UI,
worker y broker suman 2240 MiB (2.19 GiB), sin contar Ollama, cuyo máximo
separado es 2048 MiB. Son límites configurados, no memoria en reposo medida.

El broker requiere acceso al socket Docker, que equivale a autoridad elevada
sobre el daemon. Se limita a un servicio sin lógica de agente, conectado solo a
la red interna `sandbox_internal`, que vuelve a validar cada solicitud y fija
imagen, volumen, usuario, red y recursos. `eos-worker`, API, UI y Redis no
montan el socket. En Linux, configura `EOS_DOCKER_GID` con el grupo propietario
de `/var/run/docker.sock`; en Docker Desktop normalmente es `0`.

## Comprobaciones

```sh
python3.12 -m pip install -e "core[dev]"
cd core
ruff check .
ruff format --check .
mypy src/eos_api src/eos_worker
pytest
```

La prueba Compose renderiza la configuración, pero no inicia servicios ni
crea/elimina volúmenes. El límite de 256 MiB es un máximo por contenedor, no una
medición de consumo en reposo.
