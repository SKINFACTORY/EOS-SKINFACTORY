# ADR-0004: Proxy de solo lectura para las métricas por contenedor

- **Estado:** Aceptado el 2026-12-22 por el responsable del proyecto (Héctor
  Márquez), que eligió la opción 3 aceptando el riesgo de exposición de `Env`
  descrito abajo. Implementado con el servicio `metrics-docker-proxy` (perfil
  `metrics`).
- **Fecha:** 2026-12-22

## Contexto

La Fase 5 ([phase-5.md](../phase-5.md)) necesita métricas por contenedor (CPU y
memoria) para que `eos-scaler` decida. cAdvisor obtiene el nombre de cada
contenedor consultando el daemon de Docker. Sin acceso al socket registra solo
el cgroup raíz (`Cannot connect to the Docker daemon at unix:///var/run/docker.sock`),
y el escalador no puede separar una app de otra.

cAdvisor es una imagen de terceros que corre como root y monta el sistema de
archivos del host. Dar acceso directo al socket equivale a `root` en el NAS.

## Opciones

1. **Montar el socket en cAdvisor.** Descartada: cualquier fallo de cAdvisor es
   `root` en el host.
2. **Usar `docker-socket-proxy` existente** (ADR-0003). Descartada: permite
   `POST` y `DELETE`, así que cAdvisor podría borrar contenedores.
3. **Proxy nuevo de solo lectura** (`metrics-docker-proxy`): `CONTAINERS=1`,
   `INFO=1`, `POST=0`, `DELETE=0`, el resto de familias a 0, socket montado en
   `:ro`, red `metrics_net` interna. cAdvisor llega a él con `DOCKER_HOST`.
   **Propuesta actual.**
4. **Quitar `--docker_only`.** cAdvisor exportaría métricas sin nombre de
   contenedor, por ID completo. El escalador no podría asociar métricas a apps
   sin otra fuente de correspondencia.

## Decisión propuesta

Opción 3, con los límites que se describen abajo.

- `metrics-docker-proxy` es el **único** servicio, además de `docker-socket-proxy`
  y `eos-sandbox`, que monta el socket. Es una excepción a la regla de
  `.claude/CLAUDE.md`, y solo entra si este ADR se acepta.
- cAdvisor no tiene socket. Solo habla con el proxy por `tcp://metrics-docker-proxy:2375`.
- El escalador sigue sin tocar Docker: lee Prometheus y propone.

## Consecuencias y límites conocidos

- **Riesgo real: exposición de variables de entorno.** Tecnativa filtra por familia
  de endpoint y método, no por contenido. Con `CONTAINERS=1`, el endpoint
  `GET /containers/{id}/json` devuelve el campo `Env` de **todos** los contenedores,
  incluidas contraseñas de `eos-core`, `postgres` o `redis`. Un compromiso de
  cAdvisor (imagen de terceros, root, con el host montado) permitiría leerlas.
  Mitigación posible: que cAdvisor use solo `GET /containers/json` y
  `/containers/{id}/stats`, pero el proxy no puede restringir rutas concretas.
- Un proxy de Tecnativa sigue siendo otro servicio con el socket montado. Pasa de
  "un proceso del sistema" a "dos", y eso amplía la superficie que dice ADR-0003.
- `INFO=1` expone datos del host (versión del daemon, almacenamiento, etc.).
- Alternativa que evitaría esto: métricas de cgroup sin nombre (opción 4) y un
  mapeo ID → app mantenido por `eos-deployer`, que ya conoce las etiquetas
  `eos.app=<slug>`. Requiere rediseñar la consulta del escalador.

## Estado de las métricas por contenedor (2026-12-22)
- El Docker del NAS (29.6.2) usa el snapshotter de containerd. cAdvisor v0.49.1 no puede leer sus capas y no expone métricas por contenedor.
- cAdvisor v0.60.4 no existe en gcr.io. cAdvisor v0.61.1 está en ghcr.io, pero sigue sin poder leer el socket de containerd desde el contenedor, así que tampoco sirve.
- Decisión: opción 3. Las métricas por contenedor quedan pendientes hasta tener una versión verificada de cAdvisor, o un cambio aprobado en la configuración de Docker con copia de seguridad.
- El proxy de solo lectura se mantiene en el compose. cAdvisor v0.49.1 sigue funcionando (healthy) y Prometheus tiene sus objetivos en "up".

## Decisión sobre métricas por contenedor (2026-12-22)

Se mantiene cAdvisor v0.49.1 sin métricas por contenedor. Docker 29.6.2 del NAS usa el snapshotter de containerd, que cAdvisor v0.49.1 no lee. Desactivar el snapshotter reiniciaría Docker para todas las apps, y montar el socket de containerd incumple la regla de que solo el proxy monta el socket. Se revisará en una fase posterior.
