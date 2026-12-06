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

## Fuera de esta entrega (por hacer cuando exista el equipo)

1. Elegir transporte (SSH, Slurm o API) y escribir su backend con comandos fijos
   por tipo de trabajo.
2. Persistencia: tabla de trabajos y eventos (como `app_releases`/`app_events`),
   endpoints `/api/cluster/jobs` con aprobación humana y auditoría.
3. Servicio `eos-cluster-agent` en Compose (perfil opcional) y red/credenciales
   dedicadas; el enlace 10GbE del README §4 y Tailscale para el acceso.
4. Transferencia de entradas y recogida de resultados con verificación de hash.

## Reglas que se mantienen

Toda acción sensible pide aprobación humana y queda auditada; el agente de clúster
no recibe acceso al socket de Docker; los resultados se tratan como datos no
confiables.
