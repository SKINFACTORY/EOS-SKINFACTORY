# ADR-0001: Migración inicial y adopción segura de bases existentes

- **Estado:** Aceptado
- **Fecha:** 2026-12-01

## Contexto

La fase 1 ya incluye la revisión Alembic `0001`, que crea `conversations` y
`messages`. El esquema refleja los modelos SQLAlchemy actuales: UUID como clave
primaria, marcas de tiempo, relación con borrado en cascada y unicidad de
`(conversation_id, position)`. Ejecutar migraciones automáticamente al arrancar
la API dificulta revisar y controlar cambios de esquema en producción.

Una instalación anterior puede tener estas tablas y datos, pero no la tabla
`alembic_version` (por ejemplo, si se creó el esquema fuera de Alembic). En ese
caso `upgrade head` intentaría crear tablas existentes y fallaría. Hacer la
migración condicional tabla por tabla o marcarla automáticamente podría ocultar
un esquema parcial o incompatible.

## Decisión

- Las revisiones Alembic son la fuente de verdad del esquema; `0001` se conserva
  sin cambios porque ya coincide con los modelos.
- El contenedor de la API inicia Uvicorn sin aplicar migraciones. Un operador
  ejecuta `alembic upgrade head` explícitamente antes de iniciar la versión de
  aplicación que requiere el nuevo esquema.
- Antes de ejecutar cualquier migración o `stamp` en una base real, se debe
  generar un `pg_dump` y verificar que el archivo puede leerse y restaurarse.
- La adopción de un esquema sin versión se realiza con `eos-adopt-schema`, no
  con `alembic stamp` directo. El comando compara tablas, columnas, tipos,
  nulabilidad, valores por defecto, claves y constraints contra los modelos
  que define `0001`, y solo entonces registra esa revisión.
- Si el esquema difiere, está incompleto o no se conoce su procedencia,
  `eos-adopt-schema` termina con error antes de crear `alembic_version`. No
  intenta reparar ni borrar tablas. Se conserva la copia, se investiga la
  diferencia y se prepara una migración de reparación revisada antes de volver
  a iniciar la API.

## Consecuencias

Tanto las bases nuevas como las existentes requieren un paso de migración
explícito antes de iniciar la API. Una base preexistente compatible requiere
adopción explícita; esto prioriza la preservación de datos sobre una
actualización automática ambigua. Las pruebas validan la correspondencia del
esquema, que `upgrade head` es idempotente, que el adoptador acepta un esquema
manual compatible y conserva sus datos, y que rechaza un esquema incompleto o
con tipos incompatibles.
