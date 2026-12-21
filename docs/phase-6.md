# Fase 6: autoaprendizaje de preferencias y plantillas de proyectos

**Estado: diseño inicial. Nada de esta fase está implementado.** Depende de
que las Fases 2 (memoria) y 3 (plantillas, manifiesto) ya existan, que es el
caso; no depende de la Fase 4 ni de la 5.

## Objetivo

Que EOS deje de necesitar que Héctor repita las mismas indicaciones cada vez
que pide algo parecido (estilo de código, qué plantilla usar, qué tipo de
cambios suele aprobar o rechazar), aprendiendo de las decisiones ya tomadas
en vez de partir de cero en cada conversación.

## Punto de partida (Fases 1–3)

- La Fase 2 ya da a `eos-core` memoria de proyectos, herramientas y auditoría
  de lo ejecutado.
- La Fase 3 ya tiene plantillas versionadas (`templates/`) y un manifiesto
  tipado por despliegue, con aprobación o rechazo humano registrado en
  `app_releases`/`app_events`.
- Hoy esa información se guarda pero no se **usa** para orientar la siguiente
  propuesta: cada despliegue parte de la plantilla base, sin ajustar nada a
  partir de aprobaciones o rechazos anteriores.

## Alcance

Dentro:

1. **Preferencias explícitas**: un lugar único donde se guardan reglas que
   Héctor ha dado más de una vez (ej. «usa siempre argon2 para passwords»,
   «prefiero SQLite salvo que pida lo contrario»), para aplicarlas sin
   preguntar de nuevo.
2. **Plantillas derivadas**: cuando un manifiesto aprobado se desvía de forma
   consistente de la plantilla base (los mismos parámetros, varias veces),
   proponer guardarlo como una variante nombrada de la plantilla, no una regla
   oculta aplicada en silencio.
3. **Historial de decisiones legible**: que `eos-ui` muestre, antes de pedir
   aprobación de un nuevo manifiesto, qué se aprobó o rechazó la última vez en
   un caso parecido — información para el humano, no una decisión tomada por
   el sistema.

Fuera: nada de esto decide ni aplica solo; toda preferencia aprendida se
propone y se confirma, igual que un despliegue de la Fase 3. No hay
aprendizaje de **contenido** sensible (datos de clientes, credenciales): solo
de parámetros de plantilla y estilo, nunca de lo que haya dentro de una app.

## Flujo

```text
decisión humana repetida (aprobación/rechazo, Fase 3) ──► detectar patrón
                                                               │
                                        propuesta: "¿guardar esto como
                                         preferencia / variante de plantilla?"
                                                               │
                                           aprobación humana explícita
                                                               │
                                application: se ofrece en el siguiente
                                 manifiesto propuesto, nunca se auto-aplica
```

## Componentes

| Componente | Cambio | Responsabilidad |
| --- | --- | --- |
| `eos-core` | ampliar | Detectar patrones repetidos en `app_releases`/`app_events`; proponer preferencias o variantes de plantilla. |
| `eos-ui` | ampliar | Pantalla de preferencias aprendidas (ver, editar, borrar, aprobar una nueva); mostrar el historial relevante antes de aprobar un manifiesto. |
| Plantillas (`templates/`) | ampliar | Soportar variantes con nombre (ej. `web-login/sqlite-default`), no solo la plantilla base. |

## Modelo de datos (borrador)

- `learned_preferences`: `id`, `scope` (ej. `template:web-login`, `global`),
  `key`, `value` (JSONB), `source_event_ids` (qué decisiones lo motivaron),
  `state` (`PROPOSED`, `APPROVED`, `REJECTED`, `RETIRED`).
- `template_variants`: `id`, `base_template`, `name`, `params` (JSONB),
  `created_from_release_id`, `approved_at`.

Ninguna tabla nueva guarda contenido de apps ni datos de clientes: solo
parámetros de manifiesto ya vistos antes en `app_releases`.

## Seguridad y límites

- Una preferencia aprendida nunca se aplica sola a un despliegue: se ofrece
  como opción marcada en el manifiesto propuesto, y el humano la aprueba (o
  no) como parte de la aprobación normal de la Fase 3.
- No se infiere ni se guarda nada a partir del **contenido** generado por una
  app (texto, datos de usuarios): solo de las decisiones de aprobación/rechazo
  sobre manifiestos, que ya son metadatos no sensibles.
- Una preferencia se puede retirar en cualquier momento desde `eos-ui`; al
  retirarla, deja de ofrecerse pero no se borra su historial (mismo principio
  append-only que `audit_logs`).

## Criterios de aceptación

1. Tras aprobar 3 veces el mismo ajuste sobre la plantilla base, el sistema
   propone guardarlo como preferencia o variante — y no antes de la tercera.
2. La preferencia propuesta no se aplica hasta que alguien la aprueba
   explícitamente en `eos-ui`.
3. Un despliegue posterior del mismo tipo **ofrece** la preferencia aprobada
   como opción marcada por defecto, pero el humano puede desmarcarla.
4. Retirar una preferencia no borra el historial de por qué se creó.
5. Ningún dato de contenido de apps (texto, datos de usuario) aparece en
   `learned_preferences` ni en `template_variants`.

## Decisiones (tomadas por Claude el 21/12/2026, a petición de Héctor)

- **Umbral para proponer: 3 repeticiones.** Suficiente para no ser pesado
  preguntando lo mismo, sin precipitarse a guardar algo que fue casualidad.
- **Alcance limitado a parámetros de plantilla**, no estilo de código. Más
  seguro y más fácil de entender qué ha aprendido el sistema y por qué; se
  puede ampliar más adelante si hace falta, pero no en esta primera entrega.
