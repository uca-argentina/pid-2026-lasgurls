from sqlalchemy import select, update, delete
from base_datos.configuracion import Session
from base_datos.juntada_tabla import JuntadaTabla
from base_datos.juntada_invitados_tabla import JuntadaInvitadosTabla
from base_datos.usuario_tabla import UsuarioTabla
from base_datos.categoria_tabla import CategoriaTabla
from base_datos.comentario_tabla import ComentarioTabla
from base_datos.asistencia_tabla import AsistenciaTabla
from base_datos.gasto_acciones import borrar_de_juntada as borrar_gastos_de_juntada
from base_datos.notificacion_acciones import notificar, nombre_de_usuario, resaltar, marcar_leidas_de_juntadas
from dominio.modulo_utilidades.rango_horario import ya_empezo
from dominio.juntada.recurrencia import texto_de_repeticion

# Respuesta a una invitación -> (tipo de notificación, verbo para el texto del aviso)
RESPUESTAS = {
    "Si": ("confirmacion", "confirmó"),
    "No": ("rechazo", "no va a"),
    "Tal vez": ("tal_vez", "dijo tal vez a"),
}


def agregar_juntada(sesion, juntada):
    """Agrega a la sesión las filas de la juntada (una por fecha) y sus invitaciones.
    Si se repite, todas las fechas comparten serie_id (el id de la primera). Devuelve las filas creadas."""
    repeticion = juntada.recurrencia.frecuencia if juntada.recurrencia else None
    filas = []
    for fecha in juntada.fechas:
        juntada_tabla = JuntadaTabla(
            organizador_id=juntada.organizador_id,
            titulo=juntada.titulo,
            fecha=fecha,
            hora_inicio=juntada.hora_inicio,
            hora_fin=juntada.hora_fin,
            categoria_id=juntada.categoria_id,
            visibilidad=juntada.visibilidad,
            repeticion=repeticion,
            ubicacion=juntada.ubicacion or None,
            descripcion= juntada.descripcion,
            cantidad_elemento= juntada.cantidad_elemento,
            
        )
        sesion.add(juntada_tabla)
        filas.append(juntada_tabla)
    sesion.flush()  # para que cada fila tenga id

    for juntada_tabla in filas:
        if repeticion:
            juntada_tabla.serie_id = filas[0].id
        for usuario_id in juntada.invitados_ids:
            sesion.add(
                JuntadaInvitadosTabla(
                    juntada_id=juntada_tabla.id,
                    usuario_id=usuario_id,
                    estado="Pendiente",
                )
            )
    return filas


def guardar(juntada):
    with Session() as sesion:
        filas = agregar_juntada(sesion, juntada)
        sesion.commit()
        return filas[0].id


def obtener_por_id(juntada_id):
    with Session() as sesion:
        return sesion.get(JuntadaTabla, juntada_id)


def obtener_invitaciones_de_usuario(usuario_id):
    with Session() as sesion:
        consulta = select(JuntadaInvitadosTabla).where(JuntadaInvitadosTabla.usuario_id == usuario_id)
        return sesion.scalars(consulta).all()


def obtener_invitados_de_juntada(juntada_id):
    with Session() as sesion:
        consulta = select(JuntadaInvitadosTabla).where(JuntadaInvitadosTabla.juntada_id == juntada_id)
        return sesion.scalars(consulta).all()


def responder_invitacion(juntada_id, usuario_id, nueva_respuesta, ahora, toda_la_serie=False):
    """Solo se puede responder una invitación Pendiente o Tal vez. Si todos dicen que No, la juntada se borra."""
    if nueva_respuesta not in ("Si", "No", "Tal vez"):
        return False

    with Session() as sesion:
        juntadas_ids = _juntadas_de_la_serie(sesion, juntada_id) if toda_la_serie else [juntada_id]
        consulta = (
            update(JuntadaInvitadosTabla)
            .where(
                (JuntadaInvitadosTabla.juntada_id.in_(juntadas_ids))
                & (JuntadaInvitadosTabla.usuario_id == usuario_id)
                & (JuntadaInvitadosTabla.estado.in_(["Tal vez", "Pendiente"]))
            )
            .values(estado=nueva_respuesta)
        )

        resultado = sesion.execute(consulta)

        if resultado.rowcount > 0:
            marcar_leidas_de_juntadas(sesion, usuario_id, juntadas_ids, "reprogramacion")
            juntada = sesion.get(JuntadaTabla, juntada_id)
            cuando = (
                f"({texto_de_repeticion(juntada.repeticion, juntada.fecha).lower()})"
                if toda_la_serie and juntada.serie_id
                else f"del {juntada.fecha:%d/%m}"
            )
            tipo, verbo = RESPUESTAS[nueva_respuesta]
            texto = f"{nombre_de_usuario(sesion, usuario_id)} {verbo} {resaltar(juntada.titulo)} {cuando}"
            notificar(sesion, [juntada.organizador_id], tipo, texto, ahora, juntada)

        if resultado.rowcount > 0 and nueva_respuesta == "No":
            _borrar_si_todos_rechazaron(sesion, juntadas_ids, ahora)

        sesion.commit()

        return resultado.rowcount > 0


def _juntadas_de_la_serie(sesion, juntada_id):
    juntada = sesion.get(JuntadaTabla, juntada_id)
    if juntada is None or juntada.serie_id is None:
        return [juntada_id]
    consulta = select(JuntadaTabla.id).where(JuntadaTabla.serie_id == juntada.serie_id)
    return sesion.scalars(consulta).all()


def _juntada_editable(sesion, juntada_id, organizador_id, ahora):
    """Devuelve la juntada si existe, la organiza organizador_id y todavía no empezó. Si no, None."""
    juntada = sesion.get(JuntadaTabla, juntada_id)
    if (
        juntada is None
        or juntada.organizador_id != organizador_id
        or ya_empezo(juntada.fecha, juntada.hora_inicio, ahora)
    ):
        return None
    return juntada


def agregar_descripcion(juntada_id, organizador_id, descripcion, cantidad, ahora):
    with Session() as sesion:
        juntada=_juntada_editable(sesion, juntada_id, organizador_id,ahora)
        if juntada is None:
            return False
        juntada.descripcion=descripcion,
        juntada.cantidad_elemento=cantidad,
        
        sesion.commit()
        return True
    


def cancelar_juntada(juntada_id, organizador_id, ahora):
    with Session() as sesion:
        juntada = _juntada_editable(sesion, juntada_id, organizador_id, ahora)
        if juntada is None:
            return False
        consulta = select(JuntadaInvitadosTabla.usuario_id).where(
            JuntadaInvitadosTabla.juntada_id == juntada_id,
        )
        texto = (
            f"{nombre_de_usuario(sesion, organizador_id)} canceló {resaltar(juntada.titulo)} del {juntada.fecha:%d/%m}"
        )
        notificar(sesion, sesion.scalars(consulta).all(), "cancelacion", texto, ahora)
        _borrar_juntada(sesion, juntada_id)
        sesion.commit()
        return True


def cancelar_serie(juntada_id, organizador_id, ahora):
    with Session() as sesion:
        juntada = _juntada_editable(sesion, juntada_id, organizador_id, ahora)
        if juntada is None or juntada.serie_id is None:
            return False
        consulta = select(JuntadaTabla).where(JuntadaTabla.serie_id == juntada.serie_id)
        juntadas_ids = [
            fila.id for fila in sesion.scalars(consulta).all() if not ya_empezo(fila.fecha, fila.hora_inicio, ahora)
        ]

        consulta = select(JuntadaInvitadosTabla.usuario_id).where(
            JuntadaInvitadosTabla.juntada_id.in_(juntadas_ids),
        )
        repeticion = texto_de_repeticion(juntada.repeticion, juntada.fecha) or "la serie"
        texto = f"{nombre_de_usuario(sesion, organizador_id)} canceló todas las fechas de {resaltar(juntada.titulo)} ({repeticion.lower()})"
        notificar(sesion, sesion.scalars(consulta).all(), "cancelacion", texto, ahora)
        for id_a_borrar in juntadas_ids:
            _borrar_juntada(sesion, id_a_borrar)
        sesion.commit()
        return True


def reprogramar_juntada(juntada_id, organizador_id, reprogramacion, ahora):
    with Session() as sesion:
        juntada = _juntada_editable(sesion, juntada_id, organizador_id, ahora)
        if juntada is None:
            return False

        juntada.fecha = reprogramacion.fecha
        juntada.hora_inicio = reprogramacion.hora_inicio
        juntada.hora_fin = reprogramacion.hora_fin
        juntada.serie_id = None
        juntada.repeticion = None

        sesion.execute(
            update(JuntadaInvitadosTabla)
            .where(
                JuntadaInvitadosTabla.juntada_id == juntada_id,
                JuntadaInvitadosTabla.estado.in_(["Si", "Tal vez"]),
            )
            .values(estado="Pendiente")
        )

        consulta = select(JuntadaInvitadosTabla.usuario_id).where(
            JuntadaInvitadosTabla.juntada_id == juntada_id,
            JuntadaInvitadosTabla.estado != "No",
        )
        texto = (
            f"{nombre_de_usuario(sesion, organizador_id)} reprogramó {resaltar(juntada.titulo)} "
            f"para el {juntada.fecha:%d/%m} de {juntada.hora_inicio:%H:%M} a {juntada.hora_fin:%H:%M}"
        )
        notificar(sesion, sesion.scalars(consulta).all(), "reprogramacion", texto, ahora, juntada)
        sesion.commit()
        return True


def darse_de_baja(juntada_id, usuario_id, ahora):
    with Session() as sesion:
        juntada = sesion.get(JuntadaTabla, juntada_id)
        if juntada is None or ya_empezo(juntada.fecha, juntada.hora_inicio, ahora):
            return False

        consulta = (
            update(JuntadaInvitadosTabla)
            .where(
                (JuntadaInvitadosTabla.juntada_id == juntada_id)
                & (JuntadaInvitadosTabla.usuario_id == usuario_id)
                & (JuntadaInvitadosTabla.estado == "Si")
            )
            .values(estado="No")
        )
        resultado = sesion.execute(consulta)

        if resultado.rowcount == 1:
            texto = f"{nombre_de_usuario(sesion, usuario_id)} se bajó de {resaltar(juntada.titulo)} del {juntada.fecha:%d/%m}"
            notificar(sesion, [juntada.organizador_id], "baja", texto, ahora, juntada)
            _borrar_si_todos_rechazaron(sesion, [juntada_id], ahora)

        sesion.commit()
        return resultado.rowcount == 1


def _borrar_si_todos_rechazaron(sesion, juntadas_ids, ahora):
    eliminadas = []
    for juntada_id in juntadas_ids:
        consulta = select(JuntadaInvitadosTabla.estado).where(JuntadaInvitadosTabla.juntada_id == juntada_id)
        estados = sesion.scalars(consulta).all()
        if estados and all(estado == "No" for estado in estados):
            eliminadas.append(sesion.get(JuntadaTabla, juntada_id))
    if not eliminadas:
        return

    primera = min(eliminadas, key=lambda juntada: juntada.fecha)
    if len(eliminadas) == 1:
        texto = f"Nadie va a ir a {resaltar(primera.titulo)} del {primera.fecha:%d/%m}, así que se eliminó"
    else:
        repeticion = texto_de_repeticion(primera.repeticion, primera.fecha)
        cuando = f" ({repeticion.lower()})" if repeticion else ""
        texto = (
            f"Nadie va a ir a {resaltar(primera.titulo)}{cuando}, así que se eliminaron las {len(eliminadas)} fechas"
        )
    notificar(sesion, [primera.organizador_id], "eliminada", texto, ahora)
    for juntada in eliminadas:
        _borrar_juntada(sesion, juntada.id)


def _borrar_juntada(sesion, juntada_id):
    """Borra la juntada y todo lo que depende de ella (gastos, comentarios, asistencias, invitaciones)."""
    borrar_gastos_de_juntada(sesion, juntada_id)
    sesion.execute(delete(ComentarioTabla).where(ComentarioTabla.juntada_id == juntada_id))
    sesion.execute(delete(AsistenciaTabla).where(AsistenciaTabla.juntada_id == juntada_id))
    sesion.execute(delete(JuntadaInvitadosTabla).where(JuntadaInvitadosTabla.juntada_id == juntada_id))
    sesion.execute(delete(JuntadaTabla).where(JuntadaTabla.id == juntada_id))


def obtener_organizadas(usuario_id, fecha, fecha_fin=None):
    """Juntadas que organiza el usuario entre dos fechas. Devuelve una fila por invitado:
    (juntada, nombre_invitado, estado, nombre_categoria, color_categoria, invitado_id)."""
    with Session() as sesion:
        consulta = (
            select(
                JuntadaTabla,
                UsuarioTabla.nombre,
                JuntadaInvitadosTabla.estado,
                CategoriaTabla.nombre,
                CategoriaTabla.color,
                UsuarioTabla.id,
            )
            .outerjoin(CategoriaTabla, CategoriaTabla.id == JuntadaTabla.categoria_id)
            .outerjoin(JuntadaInvitadosTabla, JuntadaInvitadosTabla.juntada_id == JuntadaTabla.id)
            .outerjoin(UsuarioTabla, UsuarioTabla.id == JuntadaInvitadosTabla.usuario_id)
            .where(JuntadaTabla.organizador_id == usuario_id, JuntadaTabla.fecha.between(fecha, fecha_fin or fecha))
            .order_by(JuntadaTabla.id, UsuarioTabla.nombre)
        )
        return sesion.execute(consulta).all()


def obtener_invitaciones_del_calendario(usuario_id, fecha, fecha_fin=None):
    """Invitaciones del usuario entre dos fechas, más todas las que todavía tiene sin responder.
    Devuelve filas (invitacion, juntada, nombre_organizador, nombre_categoria, color_categoria)."""
    with Session() as sesion:
        consulta = (
            select(
                JuntadaInvitadosTabla, JuntadaTabla, UsuarioTabla.nombre, CategoriaTabla.nombre, CategoriaTabla.color
            )
            .join(JuntadaTabla, JuntadaTabla.id == JuntadaInvitadosTabla.juntada_id)
            .join(UsuarioTabla, UsuarioTabla.id == JuntadaTabla.organizador_id)
            .outerjoin(CategoriaTabla, CategoriaTabla.id == JuntadaTabla.categoria_id)
            .where(
                JuntadaInvitadosTabla.usuario_id == usuario_id,
                JuntadaInvitadosTabla.estado != "No",
                (JuntadaTabla.fecha.between(fecha, fecha_fin or fecha))
                | JuntadaInvitadosTabla.estado.in_(["Pendiente", "Tal vez"]),
            )
        )
        return sesion.execute(consulta).all()


def obtener_invitados_de_juntadas(juntadas_ids):
    """Devuelve filas (juntada_id, invitado_id, nombre, estado)."""
    if not juntadas_ids:
        return []
    with Session() as sesion:
        consulta = (
            select(JuntadaInvitadosTabla.juntada_id, UsuarioTabla.id, UsuarioTabla.nombre, JuntadaInvitadosTabla.estado)
            .join(UsuarioTabla, UsuarioTabla.id == JuntadaInvitadosTabla.usuario_id)
            .where(JuntadaInvitadosTabla.juntada_id.in_(juntadas_ids))
            .order_by(UsuarioTabla.nombre)
        )
        return sesion.execute(consulta).all()
