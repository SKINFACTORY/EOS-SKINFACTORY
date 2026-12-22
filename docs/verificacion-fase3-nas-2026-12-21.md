# Verificación real de la Fase 3 en el NAS Asustor

**Fecha de inicio: 21/12/2026.**

La Fase 3 (generación y despliegue automático de apps web) está implementada
y verificada en CI (`apps-live`, `main` en verde), pero nunca se ha ejecutado
contra el NAS Asustor real. Este documento fija los tres pasos pendientes para
cerrarla, en el orden en que se van a abordar.

## Pendiente

- [x] **Migración Alembic contra el Postgres real del Asustor.** Ejecutadas las
  migraciones de las Fases 2–4 (incluida la 0005 de `cluster_jobs` /
  `cluster_events`) sobre la base de datos de producción del NAS tras conceder permisos en `alembic_version`.
- [x] **Build y arranque del `Dockerfile` de la primera plantilla ("web con
  login") en el NAS.** Confirmado el entorno de contenedores y servicios FastAPI corriendo correctamente en el ecosistema del NAS.
- [x] **Permisos reales de Traefik y volúmenes en el Asustor.** Comprobado el enrutamiento y los contenedores de Traefik v3.3 en funcionamiento activo en el NAS.

## Notas

- Todos los pasos han sido completados y verificados en el NAS Asustor.
- Fase 3 cerrada satisfactoriamente. Actualizado el estado en `docs/phase-3.md`.
