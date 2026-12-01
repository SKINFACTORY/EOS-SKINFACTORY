# Fase 2: base de cola ARQ y ejecución aislada

Este documento describe el primer entregable del worker. El flujo integrado de
planificación, aprobaciones, migraciones y auditoría PostgreSQL está en
[`phase-2.md`](phase-2.md); esa guía es la referencia actual de Fase 2.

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
pero ambas se rechazan y no se encolan. El flujo actualizado añade confirmación
humana para `WRITE`; la confirmación no habilita operaciones destructivas o
privilegiadas.

## Persistencia y auditoría

Redis conserva la cola en `redis_data`; los archivos de trabajo se conservan
en `workspace_data` y los eventos JSON Lines se agregan en
`worker_audit_data`. El servicio broker no escribe esos datos en PostgreSQL.
El registro `audit_logs` en PostgreSQL y su modelo de permisos se detallan en
`phase-2.md`.

ARQ tiene `keep_result=0`, `keep_result_forever=False` y `log_results=False`:
no crea resultados consultables en Redis ni registra el valor devuelto por el
job. Redis AOF conserva mensajes y metadatos de cola configurados, nunca el
contenido de `Job.result()`. El consumidor actualizado encola un UUID y persiste
estado y metadatos hash en PostgreSQL sin guardar el contenido del archivo.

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
