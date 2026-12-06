# Fase 3: generación y despliegue automático de apps web

**Estado: implementado en código, sin desplegar de extremo a extremo. Faltan el proxy de socket (ADR-0003 *Propuesto*) y la verificación en vivo (ver «Entregables»).** Este documento
fija el alcance, la arquitectura y los criterios de aceptación antes de escribir
código. Lo implementado hasta hoy está en [phase-2.md](phase-2.md).

## Objetivo

Cumplir el criterio del README §13: «Crea una web con login y despliégala»
produce **código, contenedor y URL**, con aprobación humana explícita antes de
desplegar y con todo el rastro en `audit_logs`.

## Punto de partida (Fase 2)

- `eos-core` planifica, clasifica el riesgo y deja las acciones `WRITE` en
  `PENDING_APPROVAL`; el worker ejecuta solo identificadores de acción.
- La allowlist solo permite leer archivos, crear archivos vacíos y crear
  directorios dentro del workspace. No hay escritura de contenido.
- El sandbox no tiene red, usa argv fijo, usuario no-root y raíz de solo lectura.
- Traefik usa un proveedor de **archivo único** (`dynamic.yml`) con un único
  entrypoint HTTP en `:8080`. No hay TLS ni proveedor Docker.
- `eos-sandbox` ya monta `/var/run/docker.sock`. Es equivalente a root en el
  host; la Fase 3 no debe ampliar ese acceso (ver «Seguridad»).

## Alcance

Dentro:

1. Generar el código de una app a partir de una plantilla vetada.
2. Construir su imagen y arrancarla en una red aislada con límites de recursos.
3. Publicarla con URL propia a través de Traefik.
4. Versionar cada release y poder volver a la anterior (rollback).
5. Auditar cada paso.

Fuera (fases posteriores o decisión aparte): K3s y escalado de apps
(Fases 4–5), reparto al superordenador (Fase 4), exposición pública a Internet,
dominios propios, multiusuario, plantillas aprendidas (Fase 6) y backups
verificados de los volúmenes de las apps (Fase 7; aquí solo se etiquetan).

## Flujo

```text
intención ─► plan (Fase 2) ─► generar código ─► manifiesto de despliegue
                                                      │
                          aprobación humana (hash del manifiesto)
                                                      │
              build ─► arranque aislado ─► healthcheck ─► ruta en Traefik
                                                      │
                                        release registrada + auditoría
```

1. **Generar.** El planificador elige una plantilla y rellena parámetros
   (nombre, páginas, campos). El código se escribe en el workspace del proyecto
   dentro del sandbox, sin red.
2. **Manifiesto.** Un documento tipado (Pydantic) describe exactamente qué se
   desplegará: slug, plantilla y versión, hash del código fuente, imagen,
   puerto interno, límites de memoria/CPU/PIDs, volúmenes, variables y URL.
3. **Aprobar.** El humano ve el manifiesto y aprueba con el mecanismo actual
   (`X-EOS-Approval-Token`). La aprobación queda ligada al **hash del
   manifiesto**: si algo cambia después, hay que aprobar de nuevo.
4. **Desplegar.** Solo `eos-deployer` toca Docker. Construye, arranca la
   release nueva, espera el healthcheck, cambia la ruta y solo entonces para la
   anterior (blue-green simple).
5. **Registrar.** Release, estado y eventos en PostgreSQL y `audit_logs`.

## Componentes

| Componente | Cambio | Responsabilidad |
| --- | --- | --- |
| `eos-core` | ampliar | Plantillas, manifiesto, endpoints `/api/apps/...`, estados de despliegue. |
| `eos-worker` | ampliar | Nueva acción allowlisted `write_file` (ruta validada dentro del workspace, tamaño máximo, sin `..` ni symlinks) para materializar la plantilla. `DESTRUCTIVE` y `PRIVILEGED` siguen rechazadas. |
| `eos-deployer` | **nuevo** | Único servicio con acceso a Docker para apps. Recibe solo el ID de un despliegue aprobado y lee el manifiesto de PostgreSQL; nunca ejecuta texto del modelo. |
| Traefik | cambiar proveedor | Pasar de `filename` a `directory` (con `watch`) para leer un `.yml` por app desde un volumen montado en solo lectura. Sin proveedor Docker. |
| `eos-ui` | ampliar | Pantalla de aprobación con el manifiesto y lista de apps y releases. |

`eos-deployer` es la aplicación del principio del README §8: la IA propone, el
sistema valida y un servicio mínimo ejecuta tras la aprobación; el modelo nunca
tiene acceso directo al daemon.

## Plantillas y generación

- Una plantilla es un directorio versionado en el repositorio: código base,
  `Dockerfile`, lockfile de dependencias, tests y healthcheck.
- **El `Dockerfile` y las dependencias salen de la plantilla, no del modelo.**
  El modelo rellena parámetros y escribe código de aplicación dentro de rutas
  permitidas. Así el build no necesita red abierta ni acepta paquetes
  arbitrarios en la v1.
- Primera plantilla: «web con login» (backend FastAPI, contraseñas con hash
  `argon2`, sesiones con cookie `HttpOnly`/`SameSite`, SQLite en volumen con
  nombre). Tests incluidos; se ejecutan en el sandbox sin red antes de poder
  proponer el despliegue.
- Cada app tiene su repositorio Git en un volumen (`apps_src`); cada release es
  un commit con tag. El estado nunca vive en el contenedor.

## Modelo de datos (borrador)

Migración Alembic aditiva; ningún cambio destructivo sobre tablas de Fase 2.

- `app_projects`: `id`, `slug` (único, `[a-z0-9-]{3,32}`), `template`,
  `created_at`.
- `app_releases`: `id`, `project_id`, `version`, `source_hash`, `manifest_hash`,
  `manifest` (JSONB), `image_ref`, `created_at`.
- `deployments`: `id`, `release_id`, `state` (`PENDING_APPROVAL`, `APPROVED`,
  `BUILDING`, `STARTING`, `LIVE`, `FAILED`, `ROLLED_BACK`, `STOPPED`),
  `approved_manifest_hash`, `error_code`, marcas de tiempo.

El rol `eos_app` conserva el patrón de la Fase 2: sin `UPDATE`/`DELETE` sobre
`audit_logs`. No se guardan prompts ni código en claro en los logs de auditoría;
solo hashes, tamaños y metadatos.

## Seguridad

- **Aprobación por manifiesto.** El despliegue es siempre `PENDING_APPROVAL`;
  README §9 exige confirmación explícita. `eos-deployer` rechaza cualquier
  despliegue cuyo hash actual difiera de `approved_manifest_hash`.
- **Acceso a Docker.** `eos-deployer` no recibe el socket completo: se diseña
  con un proxy de socket que solo permita las llamadas necesarias (build, crear,
  arrancar, parar y borrar contenedores con la etiqueta `eos.app=true`). La
  elección concreta se fija en un ADR antes de implementar. Hasta entonces no se
  añade ningún montaje nuevo del socket.
- **Aislamiento de la app.** Red propia `apps_net`, sin ruta a PostgreSQL, Redis
  ni Ollama; `cap_drop: ALL`, `no-new-privileges`, usuario no-root, raíz de solo
  lectura con `tmpfs` explícito, `mem_limit`, `cpus` y `pids_limit` obligatorios
  en el manifiesto. Sin puertos publicados: solo Traefik llega a la app.
- **Secretos.** Los genera y guarda `eos-deployer` (Docker Secrets o archivo
  fuera del repositorio); nunca pasan por el contexto del modelo ni por Git.
- **Código generado = no confiable.** Se ejecuta solo en contenedores de la
  app, no en el plano de control. Los tests y el análisis estático corren en el
  sandbox sin red.
- **Presupuesto de memoria.** Las apps no cuentan en los 3 GB del plano de
  control, pero hay un tope global configurable (`EOS_APPS_MAX_TOTAL_MEMORY`);
  el despliegue que lo superaría se rechaza antes de construir.
- **Exposición.** Mientras no exista autenticación de usuario, la URL de las
  apps hereda `EOS_BIND_ADDRESS` (local por defecto).

## Enrutado y URL

`eos-deployer` escribe `apps/<slug>.yml` en el volumen que Traefik lee. Traefik
no necesita el socket. La regla propuesta es por host
(`<slug>.${EOS_APPS_DOMAIN}`), lo que evita colisiones de rutas con
`/api` y el panel. Se devuelve la URL al usuario solo cuando el healthcheck de la
release ha pasado.

## Persistencia, versiones y rollback

- Datos de cada app en volúmenes con nombre y etiqueta `eos.app=<slug>` para que
  la Fase 7 los incluya en backups.
- Imagen etiquetada `eos-app/<slug>:<version>`; las N últimas se conservan.
- Rollback = redesplegar la release anterior por el mismo flujo, con su propia
  aprobación. Nunca `docker compose down -v` ni borrado de volúmenes de datos
  como parte de un despliegue o rollback; borrar una app y sus datos es una
  acción `DESTRUCTIVE` separada, fuera de esta fase.

## Criterios de aceptación

Verificables con un script `scripts/verify_phase3.sh` análogo al de la Fase 2:

1. «Crea una web con login y despliégala» produce código en `apps_src`, una
   imagen y una URL que responde 200 en el healthcheck.
2. Sin aprobación, `eos-deployer` no construye ni arranca nada.
3. Cambiar el manifiesto tras aprobar invalida la aprobación.
4. Desde el contenedor de la app no hay conectividad a PostgreSQL, Redis ni
   Ollama.
5. Los límites de memoria, CPU y PIDs declarados están aplicados al contenedor.
6. Registro, login y sesión funcionan; los datos persisten tras redesplegar.
7. Un rollback devuelve la release anterior sin perder datos.
8. Cada transición queda en `audit_logs` sin contenido en claro.
9. `ruff`, `mypy` y `pytest` pasan; la medición de reposo del plano de control
   (Fase 2) sigue por debajo de 3 GB con `eos-deployer` añadido.

## Entregables (cada uno con tests y PR propio)

1. `write_file` en la allowlist y validación de rutas. **Hecho en la capa
   worker/sandbox**: creación exclusiva (no sobrescribe, no sigue symlinks, el
   directorio padre debe existir), máximo 65 536 bytes UTF-8, y la auditoría
   del sandbox guarda solo hash y tamaño del contenido. Aún **no** lo puede
   proponer el planificador de `eos-core` (`PlannedCommand` sigue con un solo
   argumento); al exponerlo habrá que evitar el contenido en claro en
   `audit_logs`. No se ha ejecutado todavía dentro del contenedor sandbox.
2. Esquema del manifiesto, plantilla «web con login» y su suite de tests.
   **Hecho**: `eos_core.apps.manifest` (modelo Pydantic estricto e inmutable con
   hash canónico; el endurecimiento es `Literal`, no configurable; sin secretos
   en `env`; volúmenes con nombre bajo `/data`; imagen, host y volúmenes ligados
   al `slug`), `eos_core.apps.templates` (carga de `template.json`, hash del
   código y `manifest_from_template`) y `templates/web-login/` (FastAPI, argon2id,
   cookie `HttpOnly`/`SameSite=Lax`/`Secure` por defecto, bloqueo tras 5 fallos,
   SQLite en `/data`, `requirements.txt` con hashes y `Dockerfile` no-root).
   **No verificado**: el `Dockerfile` no se ha construido ni la app se ha
   ejecutado en contenedor (sin daemon de Docker en el entorno de desarrollo);
   ni el planificador ni nada en `eos-core` usa aún el manifiesto. Con HTTP local
   (sin TLS) la cookie `Secure` no viaja: el despliegue tendrá que pasar
   `cookie_secure=false` de forma explícita y visible en el manifiesto aprobado.
3. ADR del acceso a Docker de `eos-deployer` y el servicio mínimo.
   **Parcial**: [ADR-0003](adr/0003-acceso-a-docker-de-eos-deployer.md)
   (estado *Propuesto*: proxy de socket más control en código) y el paquete
   `eos_deployer` con la política (hash aprobado, presupuesto de memoria, máquina
   de estados), `build_spec` (configuración del contenedor solo desde el
   manifiesto) y `Deployer.deploy` blue-green contra una interfaz `Runtime`.
   Además `eos_deployer.docker_runtime` (adaptador contra el daemon: red
   `apps_net` interna, solo actúa sobre recursos con la etiqueta `eos.app`, nunca
   borra volúmenes) y `eos_deployer.routes` (un archivo de Traefik por app,
   escritura atómica, prioridad mayor que `/api/actions` para que el panel no
   intercepte `/api/...` de la app). Probado contra un daemon Docker real: build,
   arranque con la spec, healthcheck, cambio de ruta, redespliegue con parada de
   la release anterior, datos del volumen conservados, release no sana retirada
   sin tocar la anterior, y rechazo sin aprobación sin crear nada.
   **Servicio HTTP**: `eos_deployer.api` (`POST /deployments`, token compartido
   `EOS_DEPLOYER_TOKEN`; sin token el servicio no arranca). El código a construir
   sale de las plantillas horneadas en la imagen (`deploy/compose/deployer/`) y se
   compara con `source_hash` y versión del manifiesto aprobado (409 si cambió).
   En Compose: `eos-deployer-init` (un `chown` del volumen de rutas) y
   `eos-deployer`, ambos en el perfil `apps` (desactivado por defecto) y **sin
   montar el socket de Docker**: usan `DOCKER_HOST` hacia el servicio
   `docker-socket-proxy` (ADR-0003 aceptado; red interna `docker_proxy`). También
   `POST /api/apps/{slug}/retire` quita contenedores y ruta y conserva los
   volúmenes. **Verificado en vivo** en el CI (`apps-live`): build, despliegue,
   Traefik, endurecimiento, redespliegue con datos, rollback y retirada.
4. Migración de tablas y endpoints `/api/apps/...`. **Hecho**: migración `0003`
   (`app_releases`; `app_events` de solo añadir, con propietario `eos_audit_owner`)
   y, en eos-core, `POST /api/apps` (propone un manifiesto y devuelve su hash),
   `GET /api/apps`, `GET /api/apps/releases/{id}`, `POST .../approve` (token
   humano + hash exacto; sin deployer configurado responde 503 sin cambiar nada) y
   `POST /api/apps/{slug}/rollback` (redespliega la release anterior ya aprobada).
   Los eventos guardan solo slug, versión, hash, estados y códigos. Probado con
   SQLite y un deployer simulado; **la migración no se ha ejecutado contra
   PostgreSQL aquí** (lo hace el CI) ni se han probado los permisos de `app_events`.
5. Traefik con proveedor `directory` y rutas por app. **Hecho y verificado en
   vivo** (job `apps-live` del CI): `providers.file.directory` (excluyente con
   `filename`) sobre el volumen `app_routes` montado en solo lectura. Traefik
   **no lee subdirectorios**, así que `eos.yml` (control plane) y las rutas de las
   apps (`<slug>.yml`, slug `eos` reservado) conviven en la raíz; un init
   (`traefik-routes-init`) copia `eos.yml` al volumen. Traefik se une a
   `apps_net` (interna).
6. Aprobación por manifiesto en la UI, rollback y `verify_phase3.sh`. **Hecho**:
   página `/apps` (proponer, ver el manifiesto y su hash, aprobar ese hash,
   volver a la release anterior; el token solo vive en memoria) y
   `scripts/verify_phase3.sh` (estático siempre; con `EOS_VERIFY_LIVE=1` ejecuta el
   flujo completo contra un stack con `--profile apps`), ejecutado en el job
   `apps-live` del CI. **No se ha ejecutado aún en el NAS Asustor** (permisos reales
   del socket y presupuesto de RAM con Ollama: `verify_phase3.sh` sin
   `EOS_VERIFY_SKIP_RAM`).

## Decisiones abiertas

- **Proxy de socket Docker**: resuelto (ADR-0003 aceptado el 2026-12-05); queda
  como evolución el daemon rootless/Podman dedicado a las apps.
- **TLS y dominio** de `EOS_APPS_DOMAIN`: hoy no hay TLS ni DNS para wildcard
  en el NAS; la v1 puede ir sobre HTTP local.
- **Base de datos por app**: implementado el servicio `apps-postgres` (perfil
  `apps`), rol y base propios por app y `DATABASE_URL` inyectada por
  eos-deployer (contraseña derivada con HMAC, nunca en manifiesto, auditoría ni
  eventos; la base se conserva al retirar la app). La plantilla `web-login` (1.1.0)
  usa PostgreSQL cuando recibe `DATABASE_URL` (driver pg8000 con hashes) y SQLite
  si no; otras plantillas deben declarar `supports_database`. Requiere `EOS_APPS_PG_PASSWORD` y `EOS_APPS_DB_SECRET` (≥32
  caracteres); sin ellos, una app con base falla con `database_unavailable`.
  `web-login` probado contra PostgreSQL 16 real en local y, en CI, con
  `EOS_VERIFY_DB=1` en `apps-live`.
- **Dependencias extra** pedidas por el usuario: `extra_requirements` en la
  propuesta (nombre, versión exacta y hashes sha256, incluidas las transitivas).
  Forman parte del hash que se aprueba y se instalan con `--require-hashes`
  desde un `requirements-extra.txt` generado solo del manifiesto aprobado.
- **Build con red limitada**: `EOS_BUILD_NETWORK` (red Docker de la build) y
  `EOS_BUILD_PIP_INDEX_URL`/`EOS_BUILD_PIP_TRUSTED_HOST` (espejo interno de PyPI)
  se pasan como `network_mode`/`buildargs`. Compose incluye el servicio opcional `pypi-mirror`
  (proxpi) y la red interna `eos_build_net`; está **sin probar en vivo** y por
  defecto la build sigue usando la red del daemon.
