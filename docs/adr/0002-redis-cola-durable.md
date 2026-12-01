# ADR-0002: Redis 7 persistente para la futura cola

- **Estado:** Aceptado
- **Fecha:** 2026-12-01

## Contexto

El entregable 2 de la fase 2 incorpora Redis 7 para preparar una cola durable,
sin introducir todavía ARQ, workers ni consumidores. Redis no se publica en
puertos del host y no necesita acceso al socket de Docker ni a otros servicios
en esta etapa.

## Decisión

- Se añade `redis:7-alpine` con política de reinicio `unless-stopped`, healthcheck
  con `redis-cli ping` y el volumen nombrado `redis_data` montado en `/data`.
- Se activa AOF con `appendfsync everysec`. Esto reduce el riesgo de perder
  datos ante un reinicio, aunque una caída abrupta aún puede perder
  aproximadamente el último segundo de escrituras; AOF no sustituye backups.
- El contenedor tiene un límite estricto de 192 MiB y Redis limita su dataset
  a 128 MiB.
  `maxmemory-policy noeviction` evita descartar silenciosamente claves de una
  cola; si se agota el presupuesto, las escrituras deben fallar y el futuro
  productor tendrá que tratar ese error. El límite deja 64 MiB para la memoria
  no contabilizada en `maxmemory`, incluida la sobrecarga del proceso y AOF.
- Redis y el servicio Compose actual `api` se conectan a `redis_internal`, una
  red dedicada con `internal: true`. `api` también se conecta a `backend`, que
  conserva la comunicación entre Traefik, API, UI, Ollama y Postgres.
- Traefik, Ollama, UI y Postgres no se conectan a `redis_internal`. El servicio
  `redis` tampoco se conecta a `backend`. `eos-core` y `eos-worker` no existen
  todavía como servicios Compose; cuando se incorporen deberán conectarse a
  ambas redes, pero no se crean placeholders en este entregable.
- Redis exige autenticación con `requirepass`; la contraseña se toma de la
  variable `REDIS_PASSWORD`, que se declara obligatoria por Compose y no tiene
  un valor secreto versionado. La API recibe el mismo secreto como
  `EOS_REDIS_PASSWORD` para el entregable futuro que consuma Redis.
- No se exponen puertos del host ni se agrega dependencia a otros servicios
  antes de que exista un consumidor.
- El servicio solo mide su estado mediante Redis. No se monta el socket Docker
  ni se habilita ejecución de comandos en el host o NAS.

## Consecuencias y límites conocidos

Redis es el único contenedor nuevo en este entregable y su límite estricto de
192 MiB mantiene su presupuesto incremental por debajo de 3 GiB. Ese tope no
demuestra el consumo real en reposo: no se dispone de una medición reproducible
para este cambio. El presupuesto total del plano de control deberá verificarse
con mediciones de la instalación completa, en el hardware y carga
representativos, antes de afirmar cumplimiento.

La prueba del CI valida la configuración renderizada por Docker Compose y no
arranca contenedores ni modifica volúmenes. Redis queda aislado hasta que un
entregable posterior conecte explícitamente los componentes autorizados.
