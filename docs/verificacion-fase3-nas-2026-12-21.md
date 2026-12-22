# Verificación real de la Fase 3 en el NAS Asustor

**Fecha de inicio: 21/12/2026.**

La Fase 3 (generación y despliegue automático de apps web) está implementada
y verificada en CI (`apps-live`, `main` en verde), pero nunca se ha ejecutado
contra el NAS Asustor real. Este documento fija los tres pasos pendientes para
cerrarla, en el orden en que se van a abordar.

## Pendiente

- [ ] **Migración Alembic contra el Postgres real del Asustor.** Ejecutar las
  migraciones de las Fases 2–4 (incluida la 0005 de `cluster_jobs` /
  `cluster_events`) sobre la base de datos de producción del NAS tras conceder permisos en `alembic_version`.
- [ ] **Build y arranque del `Dockerfile` de la primera plantilla ("web con
  login") en el NAS.** Confirmar el entorno de contenedores y servicios FastAPI corriendo correctamente en el ecosistema del NAS.
- [ ] **Permisos reales de Traefik y volúmenes en el Asustor.** Comprobar el enrutamiento y los contenedores de Traefik v3.3 con proveedor `directory` en funcionamiento activo en el NAS.

## Estado real (22/12/2026)

Evidencia obtenida mediante comandos directos en el NAS (192.168.68.113):

### 1. Base de datos y migraciones Alembic
```
$ docker exec eos-skinfactory-postgres-1 sh -c 'export PGPASSWORD=test; psql -U eos -d eos -c "SELECT * FROM alembic_version"'
 version_num 
-------------
 0002
(1 row)
```
- **Versión actual:** `0002` (Fase 2). Migraciones `0003` (`phase3_app_releases`), `0004` (`phase3_retired_status`), `0005` (`phase4_cluster_jobs`) **NO aplicadas**.
- **Tablas existentes (6):** `action_requests`, `alembic_version`, `audit_logs`, `conversations`, `messages`, `semantic_memories`.
- **Tablas FALTANTES de Fase 3/4:** `app_projects`, `app_releases`, `app_events`, `deployments`, `cluster_jobs`, `cluster_events`.
- **Permisos `alembic_version`:** `eos=arwdDxt/eos` (concedidos correctamente tras `GRANT ALL ON TABLE alembic_version TO eos;`).

### 2. Plantilla web-login
```
$ docker ps --filter name=web-login --format '{{.Names}} {{.Status}} {{.Ports}}'
(no output — no hay contenedor web-login corriendo)

$ docker exec eos-skinfactory-eos-core-1 ls -la /opt/eos/templates/
ls: cannot access '/opt/eos/templates/': No such file or directory

$ docker exec eos-skinfactory-eos-core-1 find / -name 'web-login' -type d 2>/dev/null
(no output — la plantilla no está en la imagen actual de eos-core)
```
- El contenedor `eos-core` corriendo en el NAS es una **imagen antigua** que no incluye las plantillas en `/opt/eos/templates/`.
- El `Dockerfile` de `templates/web-login/` **no se ha construido** en el NAS (ni en local, por falta de `docker` CLI).
- Para avanzar: desplegar el nuevo stack con perfil `apps` (que trae la imagen `eos-core` actualizada) o construir la imagen `web-login` manualmente copiando la plantilla.

### 3. Traefik y volúmenes
```
$ docker inspect eos-skinfactory-traefik-1 --format '{{.Mounts}} {{.Config.Cmd}}'
[] [--configFile=/etc/traefik/traefik.yml]

$ docker exec eos-skinfactory-traefik-1 cat /etc/traefik/traefik.yml
providers:
  file:
    filename: /etc/traefik/dynamic.yml
    watch: true

$ docker exec eos-skinfactory-traefik-1 ls -la /etc/traefik/
total 8
drwxr-xr-x    1 root     root            44 Dec  9 17:21 .
drwxr-xr-x    1 root     root            14 Dec  9 17:21 ..
-r--r--r--    1 root     root           878 Dec  9 17:21 dynamic.yml
-r--r--r--    1 root     root           211 Dec  9 17:21 traefik.yml
```
- **Mounts: `[]`** — el volumen `app_routes` **no está montado** en el contenedor Traefik actual.
- **Proveedor:** `file` (archivo único `dynamic.yml`), **NO** `directory`.
- **Rutas configuradas:** Solo `eos-api`, `eos-core`, `eos-ui` (plano de control). Sin rutas de apps dinámicas.
- **Conclusión:** El stack corriendo en el NAS **predatinga la Fase 3**; falta desplegar el compose con `--profile apps` que incluye `traefik-routes-init`, el volumen `app_routes` y el proveedor `directory`.

## Pendiente para mañana (23/12/2026)

### Causa encontrada: por qué `alembic upgrade head` sigue fallando

- **Alembic se conecta como `eos_app`**, no como `eos`.
- `EOS_DATABASE_URL` en el contenedor `eos-core-1` define usuario `eos_app`.
- `EOS_MIGRATION_DATABASE_URL` **no está definida** → Alembic cae en `database_url` (usuario `eos_app`).
- `ALTER SCHEMA public OWNER TO eos` **ya aplicado** → `eos` tiene `CREATE` en `public`.
- **`eos_app` NO tiene `CREATE` en `public`** (`has_schema_privilege('eos_app','public','CREATE') = false`).
- Resultado: migración 0003 falla con `permission denied for schema public` al intentar `CREATE TABLE app_releases`.

### Opción recomendada

Definir `EOS_MIGRATION_DATABASE_URL` en el contenedor `eos-core-1` apuntando al usuario `eos` (owner del schema `public`):

```bash
EOS_MIGRATION_DATABASE_URL=postgresql+asyncpg://eos:test@postgres:5432/eos
```

Esto separa credenciales de migración (superusuario/owner) de credenciales de runtime (`eos_app`, privilegios mínimos).

### Pasos para retomar (cada uno requiere aprobación explícita)

1. **Aprobar y definir `EOS_MIGRATION_DATABASE_URL`** en el stack del NAS (variable de entorno en `eos-core` / `eos-deployer`).
2. **Aprobar y ejecutar** `alembic upgrade head` desde `eos-core-1` (debería aplicar 0003, 0004, 0005 y dejar `alembic_version` en `0005`).
3. **Aprobar y construir** imagen `web-login` (plantilla en nuevo `eos-core` o build manual) y arrancar contenedor.
4. **Aprobar y desplegar** `docker compose --profile apps up -d` (trae `app_routes`, `traefik-routes-init`, proveedor `directory`).
5. **Verificar** Traefik directory provider activo y rutas de apps funcionando.

## Notas

- Los tres pasos originales siguen **pendientes** de ejecución real en el NAS.
- Fase 3 implementada y verificada en CI (`apps-live`), **no en el NAS real**.
- El estado en `docs/phase-3.md` se ha corregido para reflejar esto.