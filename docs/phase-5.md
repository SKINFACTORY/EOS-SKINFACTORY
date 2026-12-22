# Fase 5: métricas, `eos-scaler` y migración a K3s

**Estado: diseño inicial. Nada de esta fase está implementado.** Este documento
fija el alcance antes de escribir código, como exige el README §3 («cada fase
debe terminar con pruebas que pasen y documentación actualizada; no se avanza
de fase hasta que la anterior sea reproducible desde cero»). No se empieza a
construir mientras la Fase 3 no esté verificada en el NAS real y la Fase 4
no tenga, al menos, su transporte elegido.

## Objetivo

Que el sistema deje de depender de que una persona decida cuándo una app o un
servicio necesita más recursos, y pueda, dentro de políticas explícitas,
proponerlo o aplicarlo solo (README §8). Y que exista un camino probado para
pasar de Docker Compose a K3s cuando haya más de una máquina (NAS +
superordenador) sin perder datos ni reescribir todo.

## Punto de partida (Fases 1–4)

- Todo corre en Docker Compose, en una sola máquina (el NAS).
- No hay nada que mida CPU/memoria de los contenedores de forma centralizada.
- `eos-deployer` (Fase 3) ya etiqueta los contenedores de apps con
  `eos.app=true` y usa blue-green; eso es lo que `eos-scaler` necesita para
  saber qué puede tocar.
- La Fase 4 puede dar una segunda máquina real donde repartir carga, pero
  `eos-scaler` no depende de que exista: funciona igual con una sola.

## Alcance

Dentro:

1. Métricas de CPU, memoria y réplicas por contenedor/app (cAdvisor +
   Prometheus, como perfil opcional del README §6).
2. `eos-scaler`: compara esas métricas con una política declarativa
   (`deploy/policies/scaling.yaml`) y genera **propuestas**, nunca acciones
   directas.
3. Tres modos de funcionamiento, igual que describe el README §8:
   - `dry_run`: solo registra propuestas, no aplica nada.
   - `approval_required`: la propuesta espera aprobación humana en `eos-ui`.
   - `auto`: aplica sola, pero solo dentro de límites ya aprobados de
     réplicas, CPU, memoria y con un *cooldown* entre cambios.
4. Guía reproducible y probada para migrar un servicio de Compose a K3s sin
   downtime del dato (aunque sea solo del plano de apps, no del control).

Fuera (fases posteriores o decisión aparte): autoaprendizaje de qué política
usar (Fase 6), alta disponibilidad real multi-nodo y backups verificados
(Fase 7). Esta fase no decide **si** se migra todo a K3s, solo dejar el camino
probado para cuando haga falta.

## Flujo

```text
métrica (cAdvisor) ─► eos-scaler compara con policy ─► propuesta
                                                            │
                                  dry_run: solo log ────────┤
                                                            │
                      approval_required: aprobación humana ─┤
                                                            │
                              auto (dentro de límites) ──► eos-api aplica
                                                            │
                                            registro inmutable del cambio
```

`eos-scaler` **nunca** toca Docker directamente (README §8: «delegar la
ejecución real del escalado a eos-api tras validar la aprobación, para que la
IA nunca tenga root directo»). Solo lee (socket en solo lectura) y propone;
quien aplica es `eos-api`, con el mismo patrón de aprobación por hash que ya
usa `eos-deployer` en la Fase 3.

## Componentes

| Componente | Cambio | Responsabilidad |
| --- | --- | --- |
| cAdvisor + Prometheus | nuevo (perfil opcional) | Recolectar métricas de contenedores. Nunca se exponen fuera de la red interna. |
| `eos-scaler` | **nuevo** | Lee métricas, aplica la política, genera propuestas. Sin acceso de escritura a Docker. |
| `eos-api` | ampliar | Aplica el escalado ya aprobado (cambiar réplicas/límites de un servicio con etiqueta `eos.app`). |
| `eos-ui` | ampliar | Pantalla de propuestas de escalado: ver, aprobar, rechazar, histórico. |

## Modelo de datos (borrador)

Migración Alembic aditiva, mismo patrón que la Fase 3.

- `scaling_policies`: `id`, `target` (slug de app o servicio), `min_replicas`,
  `max_replicas`, `cpu_threshold`, `mem_threshold`, `cooldown_seconds`, `mode`
  (`dry_run`/`approval_required`/`auto`).
- `scaling_proposals`: `id`, `policy_id`, `metric_snapshot` (JSONB), `action`
  (`scale_up`/`scale_down`), `state` (`PENDING_APPROVAL`, `APPROVED`,
  `APPLIED`, `REJECTED`), `approved_hash`, marcas de tiempo.
- `scaling_events`: solo-añadir, igual que `audit_logs`: qué se propuso, quién
  aprobó (o que fue automático dentro de política), qué se aplicó.

## Seguridad

- `eos-scaler` no monta el socket de Docker. Lee métricas de Prometheus por la
  red interna `metrics_net` y solo propone cambios; las acciones las aplica
  `eos-api`, nunca él mismo.
- Ninguna propuesta se aplica sin pasar por `eos-api`; `eos-scaler` no tiene
  credenciales para escalar nada él mismo.
- Los límites de la política (`max_replicas`, topes de CPU/memoria) son el
  techo real incluso en modo `auto`: una propuesta que los superaría se
  rechaza, no se recorta.
- El presupuesto global de memoria del README §4 (menos de 3 GB en reposo para
  el plano de control) sigue aplicando; `eos-scaler` no puede escalar el plano
  de control, solo apps y servicios etiquetados para ello.

## Criterios de aceptación

1. Con métricas simuladas de carga alta, `eos-scaler` en `dry_run` genera una
   propuesta visible y no cambia nada.
2. En `approval_required`, la propuesta queda parada hasta que alguien la
   aprueba desde `eos-ui`.
3. En `auto`, un pico dentro de los límites de la política se aplica solo,
   respetando el *cooldown* entre cambios.
4. Una propuesta que superaría `max_replicas` o los topes de CPU/memoria se
   rechaza siempre, en los tres modos.
5. Existe una guía (`docs/k3s-migration.md`, por escribir en la implementación)
   probada al menos una vez: mover un servicio de Compose a K3s sin perder sus
   datos.
6. Todo queda en `scaling_events`, sin texto libre del modelo.

## Decisiones (tomadas por Claude el 21/12/2026, a petición de Héctor)

- **Migrar a K3s solo las apps de la Fase 3, no el plano de control.** El
  chat/agentes (Fases 1-2) se queda en Docker Compose de forma indefinida: es
  más simple, más fácil de depurar, y no hay ninguna necesidad real de
  moverlo. Solo las apps que despliega `eos-deployer` pasan a K3s cuando haga
  falta repartirlas entre varias máquinas.
- **Umbrales de escalado conservadores de partida** (los de este documento):
  se ajustan solos con el tiempo según el uso real, sin que haga falta que
  nadie los revise a mano.
