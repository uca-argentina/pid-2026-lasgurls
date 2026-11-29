# Cambios del refactor

El objetivo fue que todo el código siga una misma línea, **sin cambiar lo que hace la app**. La base de datos no cambia: no hay que migrar nada.

## Cómo se verificó

- Los 229 tests de `tests/` pasan.
- Se recorrió la app entera dos veces (versión vieja y nueva) con la hora congelada y los mismos datos: 324 pedidos (registro, login, agenda, juntadas, recurrencia, reprogramación, encuestas, check-in, comentarios, gastos, saldos, amistades, grupos, categorías, perfil y baja). Las respuestas y el estado final de la base son iguales, salvo las 4 diferencias de la sección "Arreglos".
- El detalle de una juntada del calendario (comentar, cargar gasto, validar partes, saldar, abrir por URL) se probó en Chrome con las dos versiones y muestra lo mismo.
- El formato del JavaScript se verificó comparando el árbol sintáctico antes y después: es el mismo programa.

## Convenciones

- **Python**: `snake_case` para variables, funciones, atributos y parámetros; `PascalCase` para clases; `MAYUSCULAS` para constantes. Ids con sufijo `_id` / `_ids`.
- **Tablas**: atributos en `snake_case`. Si la columna real se llama distinto, va como primer argumento: `juntada_id = Column("juntadaID", ...)`.
- **app.py**: importa los módulos de `base_datos` enteros (`juntada_acciones.guardar(...)`), usa siempre `g.usuario.id` y está ordenado por secciones.
- **Sesiones de la base**: siempre `with Session() as sesion:` y `select(...)`.
- **JavaScript**: `camelCase`; las claves que vienen de Python, en `snake_case`.
- **Formato**: `black .` (Python) y `npx prettier --write "static/*.js"` (JS), opcionales: hacen falta solo para reformatear y se instalan con internet. Finales de línea de Windows (CRLF), como el resto del repo.
- **Sin internet**: no se agregó ninguna librería. Se probó con la red cortada (tests, base local y recorrido completo) y funciona igual.

## Archivos movidos

| Antes | Ahora |
|---|---|
| `amistad.py` | `dominio/amistad.py` |
| `amistad_acciones.py` | sus funciones pasaron a `base_datos/solicitud_acciones.py` |
| `dominio/modulo_utilidades/validador_de_tipo_evento.py` (clase `ValidadorDetipoEvento`) | `dominio/modulo_utilidades/validaciones_evento.py` (funciones sueltas) |

## Nombres que cambiaron

### Dominio

| Antes | Ahora |
|---|---|
| `Agenda(..., titulo_reunion=...)`, `agenda.titulo_reunion` | `titulo` |
| `agenda.registrar_agenda()` / `juntada.registrar_juntada()` | `a_diccionario()` |
| `Juntada(organizador, ..., titulo_juntada, ..., amigos_invitados)` | `Juntada(organizador_id, ..., titulo, ..., invitados_ids)` |
| `Encuesta(organizador, ..., invitados)`, `encuesta.organizador`, `encuesta.invitados` | `organizador_id`, `invitados_ids` |
| `Comentario(juntadaID, usuarioID, ...)` | `Comentario(juntada_id, usuario_id, ...)` |
| `Grupo(creadorID, nombre, miembrosIDs)` | `Grupo(creador_id, nombre, miembros_ids)` |
| `Gasto(juntadaID, creadorID, pagadorID, ..., participantesIDs)` | `Gasto(juntada_id, creador_id, pagador_id, ..., participantes_ids)` |
| `leerMonto`, `validarDescripcion`, `repartirEnPartesIguales`, ... | `leer_monto`, `validar_descripcion`, `repartir_en_partes_iguales`, ... |
| `calcularSaldos`, `ajustarPagos` (y claves `"pagadorID"`, `"deudorID"`...) | `calcular_saldos`, `ajustar_pagos` (claves `"pagador_id"`, `"deudor_id"`...) |
| `Ubicacion.enlaceMapa()`, `enlaceEmbebido()` | `enlace_mapa()`, `enlace_embebido()` |
| `Solicitud(emisorID, receptorID)`, `puedeResponder`, `esEntre` | `Solicitud(emisor_id, receptor_id)`, `puede_responder`, `es_entre` |
| `GestorAmistades.enviarSolicitud`, `sonAmigos`, `solicitudesRecibidas`, ... | `enviar_solicitud`, `son_amigos`, `solicitudes_recibidas`, ... |
| `largoMaximo`, `centavo`, `cero` | `LARGO_MAXIMO`, `CENTAVO`, `CERO` |

Nuevas funciones compartidas: `parsear_horario(fecha, hora_inicio, hora_fin)` y `fecha_del_formulario("AAAA-MM-DD")` en `parseo_hora_fecha.py`; `validar_horario_distinto`, `validar_evento`, etc. en `validaciones_evento.py`. `Encuesta` suma `participa(usuario_id)` y `participantes_ids()`.

### Base de datos

| Antes | Ahora |
|---|---|
| Atributos `juntadaID`, `usuarioID`, `fechaHora`, `creadorID`, `gastoID`, `grupoID`, `emisorID`, ... | `juntada_id`, `usuario_id`, `fecha_hora`, `creador_id`, `gasto_id`, `grupo_id`, `emisor_id`, ... (la columna real no cambió) |
| `usuario_acciones.obtenerTodos`, `buscarPorID` | `obtener_todos`, `buscar_por_id` |
| `solicitud_acciones.obtenerTodas`, `obtenerRecibidas`, `actualizarEstado`, `eliminarAmistad`, `obtener_amigos_de_usuario` | `obtener_todas`, `obtener_recibidas`, `aceptar_solicitud` / `rechazar_solicitud`, `eliminar_amigo`, `obtener_ids_de_amigos` (+ `enviar_solicitud`) |
| `comentario_acciones.obtenerDeJuntadas`, `puedeComentar` | `obtener_de_juntadas`, `_puede_comentar` |
| `grupo_acciones.obtenerDeUsuario` | `obtener_de_usuario` |
| `gasto_acciones.obtenerDeJuntadas`, `personasDeJuntadas`, `saldosDeJuntadas`, `saldarDeuda`, `borrarDeJuntada` | `obtener_de_juntadas`, `personas_de_juntadas`, `saldos_de_juntadas`, `saldar_deuda`, `borrar_de_juntada` |
| (repetido en 3 funciones de `juntada_acciones`) | `_juntada_editable(sesion, juntada_id, organizador_id, ahora)` |
| (repetido en 4 funciones de `encuesta_acciones`) | `_cargar_existente(...)` y `_indice_de_opcion(...)` |

### Rutas (las URLs no cambiaron)

| Endpoint antes | Endpoint ahora |
|---|---|
| `comentarJuntada`, `cargarGasto`, `saldarDeuda`, `borrarGastoPropio` | `comentar_juntada`, `cargar_gasto`, `saldar_deuda`, `borrar_gasto_propio` |
| `mostrarNuevoGrupo`, `crearGrupo`, `borrarGrupoPropio` | `mostrar_nuevo_grupo`, `crear_grupo`, `borrar_grupo_propio` |
| parámetros `<juntadaID>`, `<gastoID>`, `<grupoID>`, `<receptorID>`, `<solicitudID>`, `<amigoID>` | `<juntada_id>`, `<gasto_id>`, `<grupo_id>`, `<receptor_id>`, `<solicitud_id>`, `<amigo_id>` |
| `session["usuarioID"]` | `session["usuario_id"]` (al subirlo, quien tenga la sesión abierta tiene que volver a entrar) |

### Datos del calendario (Python → `static/calendario.js`)

| Antes | Ahora |
|---|---|
| `juntadaID`, `cargarGasto`, `personasGasto`, `checkinAnticipado` | `juntada_id`, `cargar_gasto`, `personas_gasto`, `checkin_anticipado` |
| `datos.usuarioID`, `datos.errorGasto`, parámetro `?errorGasto=` | `datos.usuario_id`, `datos.error_gasto`, `?error_gasto=` |
| campos del formulario para saldar `deudorID`, `acreedorID` | `deudor_id`, `acreedor_id` |

## Arreglos

1. **Error 500 al votar una encuesta en la que no participás.** `votar_encuesta` (y `cerrar`, `confirmar`) devolvían `mostrar_encuesta(...), 400`; cuando la encuesta no se podía mostrar, eso armaba una tupla dentro de otra tupla y Flask fallaba. Ahora usan `pagina_encuesta(encuesta_id, error, 400)`, que devuelve un 404 correcto.
2. **Fecha vacía en un formulario.** Se le mostraba al usuario el error interno de Python (`time data '' does not match format '%Y-%m-%d'`). Ahora dice "El campo fecha no puede estar vacío" (nuevo evento, nueva juntada y reprogramar).
