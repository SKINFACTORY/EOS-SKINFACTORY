# ADR-0003: Acceso a Docker de `eos-deployer`

- **Estado:** Aceptado el 2026-12-05 por el responsable del proyecto
  (Héctor Márquez). Implementado con el servicio `docker-socket-proxy` (perfil
  `apps`) y la red interna `docker_proxy`.
- **Fecha:** 2026-12-05

## Contexto

La Fase 3 ([phase-3.md](../phase-3.md)) despliega apps generadas. Alguien tiene
que hablar con el daemon de Docker para construir la imagen, crear el contenedor
y pararlo. Acceso al socket de Docker equivale a `root` en el NAS: quien lo
tenga puede montar `/` en un contenedor privilegiado.

Hoy `eos-sandbox` ya monta `/var/run/docker.sock` para lanzar contenedores
efímeros. Esa exposición existe y no debe ampliarse. El modelo nunca debe tener
acceso directo al daemon (README §8): la IA propone, el sistema valida y un
servicio mínimo ejecuta tras la aprobación humana.

## Opciones

1. **Montar el socket completo en `eos-deployer`.** Simple, pero cualquier fallo
   del servicio es `root` en el host sin ninguna barrera. Descartada.
2. **Proxy de socket (p. ej. `tecnativa/docker-socket-proxy`) delante del
   daemon.** Filtra por *familia de endpoints* (contenedores, imágenes, build,
   volúmenes, redes) y por método. **No inspecciona el cuerpo** de las
   peticiones: no puede impedir que un `POST /containers/create` pida
   `Privileged` o un bind mount de `/`.
3. **Daemon Docker rootless (o Podman) dedicado a las apps.** Un compromiso
   queda limitado a ese daemon, no al host. Es la opción más fuerte, pero en el
   NAS (Asustor ADM) la disponibilidad y la estabilidad de rootless no están
   comprobadas.
4. **Construir en otro sitio** (CI externo) y solo ejecutar en el NAS. Mantiene
   el plano de control fuera de `build`, pero introduce una dependencia externa
   y no resuelve la creación de contenedores.

## Decisión propuesta

Opción 2 **más** control en código, con la opción 3 como evolución:

- `eos-deployer` es el **único** cliente del proxy. Vive en su propia red
  interna con solo dos destinos: el proxy y PostgreSQL. Sin puertos publicados.
- El proxy permite únicamente: crear/arrancar/parar/borrar/inspeccionar
  contenedores, `build` de imágenes, y crear/inspeccionar volúmenes y redes.
  Prohíbe `exec`, `swarm`, `secrets`, `plugins`, `system` y `commit`.
- Como el proxy no ve el cuerpo, **la garantía real está en el código**:
  `eos-deployer` construye la configuración del contenedor **solo** a partir de
  un `DeploymentManifest` validado (`eos_deployer.spec`). Esa función es la única
  vía hacia `containers/create`; solo emite volúmenes con nombre, nunca bind
  mounts, nunca `privileged`, nunca puertos publicados, y fija usuario, raíz de
  solo lectura, `cap_drop ALL`, `no-new-privileges`, red `apps_net` y límites.
  Tiene tests que fallan si cualquiera de esas propiedades cambia.
- `eos-deployer` solo actúa sobre despliegues aprobados cuyo hash coincide con el
  manifiesto actual, y rechaza antes de construir si se supera
  `EOS_APPS_MAX_TOTAL_MEMORY`.
- Etiqueta todo lo que crea con `eos.app=<slug>` y solo para o borra
  contenedores con esa etiqueta.

## Consecuencias y límites conocidos

- **Un compromiso del código de `eos-deployer` sigue siendo `root` en el host**:
  el proxy reduce la superficie, no la elimina. Por eso el servicio debe ser
  mínimo, sin dependencias innecesarias, sin acceso a internet y sin ejecutar
  nunca texto del modelo.
- El `build` necesita red para descargar la imagen base y las dependencias. En
  la v1 el `Dockerfile` y el lockfile con hashes salen de la plantilla, de modo
  que el contenido descargado queda fijado, pero el proceso de build **no** queda
  aislado de la red. Restringir ese egreso (mirror interno o wheelhouse
  precargado) queda como mejora abierta.
- Solo el proxy monta el socket (en solo lectura, red interna `docker_proxy`
  compartida únicamente con `eos-deployer`). `eos-sandbox` conserva su montaje
  previo; no se amplía.
- Evolución prevista: probar un daemon rootless dedicado en el NAS y, si es
  estable, pasar a la opción 3 sin cambiar la interfaz del servicio.
