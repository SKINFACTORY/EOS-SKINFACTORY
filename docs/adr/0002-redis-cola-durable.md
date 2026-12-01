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
- El contenedor tiene un límite de 768 MiB y Redis limita su dataset a 640 MiB.
  `maxmemory-policy noeviction` evita descartar silenciosamente claves de una
  cola; si se agota el presupuesto, las escrituras deben fallar y el futuro
  productor tendrá que tratar ese error.
- Redis se conecta únicamente a `redis_internal`, una red Compose dedicada con
  `internal: true`; ningún otro servicio se conecta a ella todavía. Esto evita
  el acceso de los contenedores de la red predeterminada y el acceso externo.
  La API y el worker deberán añadirse explícitamente a esta red cuando se
  implementen sus consumidores.
- No se exponen puertos del host ni se agrega dependencia a otros servicios
  antes de que exista un consumidor.
- El servicio solo mide su estado mediante Redis. No se monta el socket Docker
  ni se habilita ejecución de comandos en el host o NAS.

## Consecuencias y límites conocidos

El límite de 768 MiB acota el contenedor, pero no demuestra que el plano de
control completo cumpla el objetivo de menos de 3 GiB en reposo. Los límites
configurados de memoria son topes, no mediciones de consumo real; no se dispone
de una medición de reposo reproducible para este cambio. La suma de límites de
los servicios tampoco equivale a su consumo en reposo. Ese objetivo deberá
verificarse con mediciones de la instalación completa, en el hardware y carga
representativos, antes de afirmar cumplimiento.

La prueba del CI valida la configuración renderizada por Docker Compose y no
arranca contenedores ni modifica volúmenes. Redis queda aislado hasta que un
entregable posterior conecte explícitamente los componentes autorizados.
