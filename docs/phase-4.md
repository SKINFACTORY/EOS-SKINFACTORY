# Fase 4: integración con el superordenador y reparto de tareas

**Estado: solo interfaz y simulador. No existe todavía ningún superordenador
conectado**, así que nada de esta fase se ha probado contra un clúster real.

## Alcance de esta entrega

- `eos_core.cluster.ClusterJob`: trabajo tipado, sin shell libre. Solo tipos
  vetados (`llm_batch`, `embed_documents`, `benchmark`), rutas relativas sin `..`,
  recursos acotados y un hash `sha256:` que es lo que aprueba la persona.
- `ClusterBackend`: contrato (`submit`, `status`, `cancel`) que implementarán SSH,
  Slurm o una API. `submit` exige el hash aprobado; un backend nunca recibe texto
  libre ni comandos.
- `DryRunBackend`: simulador determinista para desarrollar y probar el flujo
  (aprobación, duplicados, recursos no disponibles, cancelación).

- Persistencia y API (migración 0005): tablas `cluster_jobs` y `cluster_events`
  (solo añadir; sin rutas ni datos del trabajo) y endpoints
  `POST /api/cluster/jobs` (propone), `GET /api/cluster/jobs` (lista), `GET /{job_id}`, `POST /{job_id}/approve`
  (token humano + hash exacto; envía al backend), `POST /{job_id}/sync` y
  `POST /{job_id}/cancel` (token humano). eos-core usa `DryRunBackend` por defecto.

- Panel en la UI (`/cluster`): propone trabajos, muestra su hash, aprueba con el
  token humano (en memoria, no se guarda), cancela y sigue el estado consultando
  `sync` cada 3 s mientras haya trabajos activos. Traefik enruta `/api/cluster` a
  eos-core.

## Fuera de esta entrega (por hacer cuando exista el equipo)

1. Elegir transporte (SSH, Slurm o API) y escribir su backend con comandos fijos
   por tipo de trabajo; el sondeo de `sync` lo hace hoy la UI; falta un sondeo en el servidor.
2. Servicio `eos-cluster-agent` en Compose (perfil opcional) y red/credenciales
   dedicadas; el enlace 10GbE del README §4 y Tailscale para el acceso.
3. Transferencia de entradas y recogida de resultados con verificación de hash.

## Reglas que se mantienen

Toda acción sensible pide aprobación humana y queda auditada; el agente de clúster
no recibe acceso al socket de Docker; los resultados se tratan como datos no
confiables.
