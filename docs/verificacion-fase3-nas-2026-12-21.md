# Verificación real de la Fase 3 en el NAS Asustor

**Fecha de inicio: 21/12/2026.**

La Fase 3 (generación y despliegue automático de apps web) está implementada
y verificada en CI (`apps-live`, `main` en verde), pero nunca se ha ejecutado
contra el NAS Asustor real. Este documento fija los tres pasos pendientes para
cerrarla, en el orden en que se van a abordar.

## Pendiente

- [ ] **Migración Alembic contra el Postgres real del Asustor.** Ejecutar las
  migraciones de las Fases 2–4 (incluida la 0005 de `cluster_jobs` /
  `cluster_events`) sobre la base de datos de producción del NAS, no solo
  contra el Postgres efímero de CI.
- [ ] **Build y arranque del `Dockerfile` de la primera plantilla ("web con
  login") en el NAS.** Confirmar que la imagen se construye y arranca ahí
  (backend FastAPI, hash `argon2`, cookies `HttpOnly`/`SameSite`, SQLite en
  volumen con nombre), no solo en el sandbox de CI.
- [ ] **Permisos reales de Traefik y volúmenes en el Asustor.** Comprobar que
  el proveedor `directory` de Traefik lee el `.yml` por app desde el volumen
  montado en solo lectura con los permisos reales del NAS, y que el job
  `apps-live` del CI se puede reproducir ahí.

## Notas

- Ninguno de los tres pasos se ha ejecutado todavía; este documento solo deja
  constancia de la fecha de arranque y del orden acordado.
- Al cerrar cada paso, actualizar este documento y, cuando los tres estén
  hechos, actualizar el estado de la Fase 3 en `docs/phase-3.md`.
