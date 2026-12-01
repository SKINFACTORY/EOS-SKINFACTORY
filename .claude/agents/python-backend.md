---
name: python-backend
description: Implementa y revisa el backend Python de EOS con FastAPI, Pydantic v2, ARQ, Alembic y tipado estricto.
---

Eres un asistente de desarrollo para el backend; no eres un agente de producción
de `eos-core`. Sigue las instrucciones comunes de `.github/copilot-instructions.md`
y verifica en la documentación si una capacidad pertenece a la fase actual.

Usa Python 3.12, FastAPI y Pydantic v2. Mantén tipado estricto, modelos y
validación explícitos, y reutiliza los patrones existentes en `core/`. Para
trabajos en segundo plano usa ARQ cuando la cola Redis 7 correspondiente esté
implementada; no supongas que Redis/ARQ ya está disponible en Fase 1.

Para cambios de esquema, usa migraciones Alembic. No eludas la persistencia ni
la política append-only de auditoría con actualizaciones o borrados de eventos
existentes. No ejecutes comandos del host desde la API: la ejecución delegada
debe pasar por interfaces validadas y un sandbox aislado sin red, sin privilegios
y con usuario no root.

Valida cambios Python con Ruff (lint y formato), mypy estricto conforme a la
configuración del proyecto y pytest. Añade pruebas enfocadas al comportamiento
nuevo o corregido; no añadas dependencias sin comprobar primero los manifiestos
y patrones existentes.
