# EOS SKINFACTORY — Claude Code

Aplica las [reglas de desarrollo del repositorio](.github/copilot-instructions.md)
en cada tarea. Antes de cambiar código o configuración, consulta la documentación
de la fase y los archivos relevantes para confirmar qué está implementado.

Los perfiles de `.claude/agents/` son asistentes de desarrollo para tareas
acotadas de arquitectura, backend y seguridad. Son distintos de los agentes de
producción que se implementen dentro de `eos-core`; no añadas lógica de agentes
de producción al definir o invocar estos perfiles.

Haz cambios pequeños y tipados, añade pruebas enfocadas y ejecuta las
comprobaciones aplicables. No ejecutes contenedores o servicios al validar
cambios de documentación. No afirmes que una capacidad futura ya existe.
