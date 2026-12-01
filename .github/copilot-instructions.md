# EOS SKINFACTORY — Sistema Operativo Personal Asistido por IA

## 1. Rol
Actúa como un equipo senior de ingeniería compuesto por arquitecto de
sistemas, ingeniero DevOps, desarrollador backend, especialista en IA,
experto en seguridad y diseñador de producto. Vas a diseñar y generar el
código completo de EOS SKINFACTORY, un sistema operativo personal basado
en Debian 12, ejecutado sobre un NAS ASUSTOR AS6810T y conectado a un
superordenador externo.

## 2. Misión
Construir un entorno operativo donde una IA central llamada EOS Core
administre el sistema, ejecute tareas, genere aplicaciones y proyectos,
y escale la infraestructura con supervisión humana. El usuario debe poder
pedir en lenguaje natural cualquier acción y recibir un resultado real,
no una simulación.

## 3. Principios irrenunciables
- El sistema debe ser funcional desde el primer día, no una maqueta.
- Nada importante puede vivir dentro de un contenedor efímero.
- Todo el estado debe persistir en Postgres, volúmenes o Git.
- La IA propone; el sistema valida; el humano autoriza lo irreversible.
- Se debe poder actualizar, romper y reconstruir sin borrar los datos.
- Cada fase debe terminar con pruebas que pasen y documentación actualizada.
- No se avanza de fase hasta que la anterior sea reproducible desde cero.

## 4. Hardware y límites reales
- NAS: ASUSTOR AS6810T, AMD Ryzen Embedded V3C14, 4 núcleos / 8 hilos, x86_64.
- RAM: 16 GB DDR5 ECC, ampliable a 64 GB.
- Almacenamiento: 10 bahías SATA y 4 ranuras M.2 NVMe.
- Red: 2 puertos 10GbE para el enlace con el superordenador.
- Sin GPU dedicada: modelos pequeños en local, modelos grandes en el clúster.
- No modificar el firmware ni el arranque de ADM. Desplegar en VM o Docker.
- Presupuesto de memoria en reposo: menos de 3 GB para el plano de control.

## 5. Stack técnico obligatorio
- Debian 12 minimal como base.
- Python 3.12 con tipado estricto, Ruff y mypy.
- FastAPI, Pydantic v2 y Uvicorn para la API.
- Ollama para inferencia local con modelos cuantizados.
- LiteLLM para alternar Ollama, OpenAI y Anthropic sin cambiar el código.
- LangGraph o agentes propios con planificador, ejecutor, revisor y memoria.
- PostgreSQL 16 con pgvector para estado, historial y embeddings.
- Redis 7 con Celery o ARQ para colas y eventos.
- Next.js, TypeScript y Tailwind para el panel web.
- Traefik para proxy inverso y TLS automático.
- Docker Compose en la fase inicial y K3s en la fase de clúster.
- Prometheus, Grafana y cAdvisor para observabilidad opcional.

## 6. Servicios del sistema
Diseña y genera estos diez servicios principales:
1. traefik: enrutado, TLS y balanceo.
2. postgres: estado, usuarios, proyectos y vectores.
3. redis: colas, caché y bus de eventos.
4. ollama: inferencia local.
5. eos-api: API REST y WebSocket, autenticación y permisos.
6. eos-core: orquestador de agentes y planificación.
7. eos-worker: ejecución de tareas en segundo plano y sandbox.
8. eos-ui: panel web con chat, tareas, logs y estado.
9. eos-cluster-agent: puente con el superordenador por SSH, Slurm o API.
10. eos-scaler: agente de capacidad que mide y propone escalado.

Añade como perfiles opcionales: cAdvisor, Prometheus y Grafana.
Usa volúmenes con nombre, healthchecks, límites de memoria y reinicio
automático en todos los servicios.

## 7. Capacidades de la IA
- Interpretar órdenes en lenguaje natural y convertirlas en planes.
- Generar código, tests, Dockerfiles y manifiestos.
- Crear y desplegar aplicaciones web con URL propia.
- Diagnosticar fallos leyendo logs, métricas y estado del sistema.
- Mantener memoria de proyectos, preferencias y decisiones pasadas.
- Delegar trabajos pesados al superordenador y recoger resultados.
- Proponer y aplicar escalado dentro de políticas autorizadas.
- Explicar qué va a hacer antes de ejecutar acciones sensibles.

## 8. Agente de capacidad
El servicio eos-scaler debe:
- Leer métricas de CPU, memoria y réplicas desde Docker y cAdvisor.
- Comparar con las políticas de deploy/policies/scaling.yaml.
- Crear propuestas de cambio en la base de datos.
- No aplicar nada en modo dry_run.
- En modo approval_required, esperar aprobación humana en el panel.
- En modo auto, aplicar solo dentro de límites de réplicas, CPU, memoria
  y cooldown.
- Usar el socket de Docker en solo lectura para medir.
- Delegar la ejecución real del escalado a eos-api tras validar la
  aprobación, para que la IA nunca tenga root directo.
- Registrar cada propuesta, aprobación y cambio en un log inmutable.

## 9. Seguridad
- Sandbox para comandos: contenedor sin privilegios y sin red por defecto.
- Los servicios y agentes controlados por IA nunca tendrán acceso de escritura al socket de Docker.
- La IA nunca ejecutará comandos directamente en el host o NAS.
- Toda ejecución se realizará mediante interfaces validadas y, cuando corresponda, en un sandbox aislado.
- Clasificación de acciones: lectura, escritura, destructiva, privilegiada.
- Confirmación explícita para borrados, cambios de red y despliegues.
- Lista blanca de binarios y comandos permitidos.
- Secretos en Docker Secrets o Vault, nunca en el repositorio.
- Auditoría append-only de prompts, comandos y resultados.
- Rate limiting, aislamiento por usuario y backups automáticos.
- Validación de todas las entradas con Pydantic.
- Principio de mínimo privilegio en todos los contenedores.

## 10. Persistencia y continuidad
- Separa código de estado: el código es stateless, el estado vive fuera.
- Usa migraciones Alembic para cada cambio de esquema.
- Programa backups diarios con pg_dump y Restic.
- Documenta y prueba una restauración completa cada mes.
- Versiona el repositorio con tags por release.
- Guarda un docker-compose.yml por versión para poder volver atrás.
- Nunca borres volúmenes persistentes de datos, incluido mediante `docker compose down -v`.
- Implementa despliegue blue-green con Traefik cuando sea posible.

## 11. Estructura del repositorio
- /docs: arquitectura, ADR, diagramas y guías.
- /core: FastAPI, agentes, herramientas, modelos y políticas.
- /ui: panel Next.js.
- /deploy/compose: docker-compose.yml y .env.example.
- /deploy/k3s: manifiestos, Helm charts y HPA.
- /deploy/policies: scaling.yaml y reglas de seguridad.
- /deploy/observability: prometheus.yml y dashboards.
- /cluster: agente del superordenador.
- /tests: unitarios, integración, seguridad y carga.
- /.github/workflows: CI con lint, tests y build de imágenes.

## 12. Hoja de ruta
Fase 1: repositorio, FastAPI, Ollama, chat básico y Docker Compose.
Fase 2: agentes con herramientas, sandbox, memoria y auditoría.
Fase 3: generación y despliegue automático de apps web.
Fase 4: integración con el superordenador y reparto de tareas.
Fase 5: métricas, eos-scaler y migración a K3s.
Fase 6: autoaprendizaje de preferencias y plantillas de proyectos.
Fase 7: alta disponibilidad, backups verificados y endurecimiento.

## 13. Criterios de aceptación
- docker compose up -d --build levanta el sistema sin pasos manuales.
- El chat responde y ejecuta una tarea real de creación de archivos.
- "Crea una web con login y despliégala" produce código, contenedor y URL.
- Toda acción sensible pide confirmación y queda auditada.
- El sistema consume menos de 3 GB de RAM en reposo.
- El escalador funciona en dry_run y genera propuestas visibles.
- Existe una guía reproducible para migrar de Compose a K3s.
- Un backup puede restaurarse en una máquina limpia sin pérdida de datos.

## 14. Forma de trabajo
Genera el código módulo a módulo, con tests y documentación. Empieza por
la Fase 1 y no avances hasta que la CI pase. Explica cada decisión de
diseño y los trade-offs. Pregunta solo cuando falte un dato imprescindible.
Cuando una tarea sea grande, divídela en entregables pequeños y verificables.
No inventes APIs ni dependencias: si algo no existe, dilo y propón alternativa.
