# Fase 7: alta disponibilidad, backups verificados y endurecimiento

**Estado: diseño inicial. Nada de esta fase está implementado.** Es
deliberadamente la última fase: el README §3 exige que cada fase anterior sea
reproducible desde cero, y esta fase es, precisamente, la que pone a prueba
que todo lo construido antes se puede recuperar y proteger de verdad. No
tiene sentido endurecer ni dar alta disponibilidad a algo que aún está
cambiando de diseño (Fases 3-6).

## Objetivo

Que un fallo de una pieza (un contenedor, un disco, el propio NAS) no tumbe
los servicios que Héctor ya depende de verdad (webs públicas, Gestoría 360º,
etc.), y que una copia de seguridad sea algo **comprobado que funciona**, no
solo un archivo que existe. Y cerrar accesos innecesarios ahora que el
sistema hace cosas reales (despliega apps, toca Docker, está expuesto a
Internet por Cloudflare).

## Punto de partida (Fases 1–6)

- Hoy hay backups (el NAS ya hace copias diarias/semanales de varias
  carpetas), pero no hay un proceso que **restaure** esas copias y compruebe
  que el resultado funciona.
- El README §10 ya pide pg_dump + Restic diarios y una restauración probada
  cada mes — eso nunca se ha llegado a automatizar ni a verificar.
- Todo corre hoy en una sola máquina (el NAS); si se cae, se cae todo. La Fase
  5 puede haber movido parte a K3s, lo que abre la puerta a tener más de una
  réplica, pero no es un requisito de esta fase.

## Alcance

Dentro:

1. **Backups verificados de verdad**: cada backup (Postgres vía `pg_dump`,
   volúmenes de apps vía Restic) termina con una restauración de prueba en un
   entorno aislado que comprueba que los datos están íntegros — no solo que el
   archivo se generó.
2. **Restauración documentada y ensayada**: una guía paso a paso, probada al
   menos una vez por Héctor o por EOS delante de él, para reconstruir el
   sistema en una máquina limpia desde los backups.
3. **Alta disponibilidad donde sea razonable con el hardware real**: que un
   contenedor caído se reinicie solo (ya lo hacen los `healthcheck` y
   `restart: unless-stopped` de fases anteriores) y, si hay más de un nodo
   (tras la Fase 5), que un servicio crítico pueda sobrevivir a la pérdida de
   uno.
4. **Endurecimiento**: revisión y cierre de accesos — qué puertos están
   expuestos a Internet, qué contenedores tienen más privilegios de los que
   necesitan, rotación de secretos, revisión de todo lo que quedó "temporal"
   en fases anteriores (ej. accesos solo por Tailscale mientras no había
   autenticación).

Fuera: esta fase no introduce funcionalidad nueva de cara a Héctor — es,
explícitamente, la fase de "que no se rompa ni lo hackeen" sobre lo que ya
existe. No decide tampoco expansión de hardware (eso es una decisión de
Héctor, no de esta fase).

## Flujo

```text
backup (pg_dump / Restic, ya existente) ──► restauración de prueba automática
                                                      │
                                   comprobación de integridad (no solo "existe")
                                                      │
                               alerta si falla ──► queda registrado, nunca en
                                                    silencio
```

## Componentes

| Componente | Cambio | Responsabilidad |
| --- | --- | --- |
| Backups (pg_dump + Restic) | ampliar | Añadir el paso de restauración de prueba tras cada backup, en un entorno aislado (no sobre producción). |
| `eos-ui` | ampliar | Panel de estado de backups: último backup, última restauración de prueba, resultado. |
| Endurecimiento | auditoría + cambios puntuales | Revisar puertos expuestos, privilegios de contenedores, secretos, y corregir lo que ya no debería seguir "temporal". |

No se introduce ningún servicio nuevo grande; es sobre todo verificación y
ajuste de lo que ya existe de las Fases 1-6.

## Modelo de datos (borrador)

- `backup_runs`: `id`, `kind` (`postgres`/`volumes`), `started_at`,
  `finished_at`, `size_bytes`, `state` (`OK`, `FAILED`).
- `restore_verifications`: `id`, `backup_run_id`, `started_at`, `finished_at`,
  `state` (`OK`, `FAILED`), `details` (qué se comprobó: que Postgres arranca,
  que una tabla conocida tiene las filas esperadas, que un volumen de app
  restaurado sirve el healthcheck de su plantilla).

## Seguridad

- La restauración de prueba corre siempre en un entorno aislado, nunca sobre
  los datos de producción (mismo principio que el sandbox de la Fase 2: nunca
  tocar lo real para probar algo).
- Revisión explícita, documentada en un ADR, de todo lo que sigue "temporal"
  desde fases anteriores (acceso por Tailscale sin autenticación, HTTP sin
  TLS en `EOS_APPS_DOMAIN`, etc.): para cada uno, decidir si se cierra, se
  mantiene con fecha de revisión, o se documenta como riesgo aceptado — nunca
  dejarlo sin decisión escrita.
- Rotación de secretos (tokens de aprobación, credenciales de bases de datos
  por app) con un procedimiento documentado, no manual cada vez.

## Criterios de aceptación

1. Un backup de Postgres se restaura solo en un entorno aislado y se
   comprueba que los datos restaurados coinciden con lo esperado.
2. Lo mismo para al menos un volumen de app de la Fase 3 (los datos tras
   restaurar permiten pasar el healthcheck de su plantilla).
3. Un fallo de restauración queda registrado y visible en `eos-ui`, nunca en
   silencio.
4. Existe una guía de reconstrucción completa, ensayada al menos una vez
   desde backups en una máquina limpia, sin pérdida de datos (el mismo
   criterio que ya pide el README §13).
5. Cada punto "temporal" detectado en la auditoría de endurecimiento tiene una
   decisión escrita (cerrado / mantenido con fecha / riesgo aceptado).

## Decisiones (tomadas por Claude el 21/12/2026, a petición de Héctor)

- **Se acepta que esta primera entrega no da redundancia real entre
  máquinas** (eso depende de que la Fase 4/5 avancen y haya un segundo
  ordenador fiable). Por ahora "alta disponibilidad" significa: reinicio
  automático si algo se cae, y backups que de verdad se ha comprobado que
  funcionan. Es una base honesta y útil mientras no haya más hardware.
- **Restauración de prueba semanal (decidido 22/12/2026)**, no diaria, tras el backup diario de la noche: suficiente para detectar un
  backup roto a tiempo, sin gastar recursos del NAS todos los días. Se puede
  pasar a diaria más adelante si el NAS lo soporta sin notarse.
