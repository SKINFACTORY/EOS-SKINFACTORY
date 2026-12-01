# ADR-0001: Migración inicial y adopción segura de bases existentes

- **Estado:** Aceptado
- **Fecha:** 2026-12-01

## Contexto

La fase 1 ya incluye la revisión Alembic `0001`, que crea `conversations` y
`messages`. El esquema refleja los modelos SQLAlchemy actuales: UUID como clave
primaria, marcas de tiempo, relación con borrado en cascada y unicidad de
`(conversation_id, position)`. El contenedor de la API ejecuta
`alembic upgrade head` antes de iniciar Uvicorn.

Una instalación anterior puede tener estas tablas y datos, pero no la tabla
`alembic_version` (por ejemplo, si se creó el esquema fuera de Alembic). En ese
caso `upgrade head` intentaría crear tablas existentes y fallaría. Hacer la
migración condicional tabla por tabla o marcarla automáticamente podría ocultar
un esquema parcial o incompatible.

## Decisión

- Las revisiones Alembic son la fuente de verdad del esquema; `0001` se conserva
  sin cambios porque ya coincide con los modelos.
- No se añade detección automática ni `create_all` al arranque de producción.
- Solo se debe adoptar una base sin versión después de una copia de seguridad
  verificada, detener temporalmente los escritores y confirmar que las tablas,
  tipos, nulabilidad, claves, constraints y reglas de borrado coinciden con
  `0001`.
- Si esa comprobación es satisfactoria, el operador puede ejecutar
  `alembic stamp 0001` con la URL de base de datos configurada de forma segura.
  `stamp` registra la revisión sin ejecutar DDL ni modificar las filas; después
  se puede ejecutar `alembic upgrade head` y verificar la versión y los datos.
- Si el esquema difiere, está incompleto o no se conoce su procedencia, no se
  debe marcar ni borrar/recrear tablas. Se conserva la copia, se investiga la
  diferencia y se prepara una migración de reparación revisada antes de volver
  a iniciar la API.

## Consecuencias

Las bases nuevas siguen aplicando `0001` automáticamente. Las bases existentes
que ya tengan exactamente ese esquema requieren una adopción explícita; esto
prioriza la preservación de datos sobre una actualización automática ambigua.
La prueba de migraciones valida tanto la correspondencia del esquema como la
conservación de un mensaje al marcar una base existente y actualizarla.

Esta entrega no añade acceso al socket Docker ni ejecución de comandos del host
por parte de la IA. La operación `stamp` es una acción administrativa explícita,
ejecutada por un operador con acceso autorizado.
