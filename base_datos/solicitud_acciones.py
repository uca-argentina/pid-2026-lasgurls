from sqlalchemy import select, update, case
from base_datos.configuracion import Session
from base_datos.solicitud_tabla import SolicitudTabla
from base_datos.usuario_tabla import UsuarioTabla
from dominio.amistad import GestorAmistades, PENDIENTE, ACEPTADA, RECHAZADA, ELIMINADA


def obtener_todas():
    with Session() as sesion:
        return sesion.scalars(select(SolicitudTabla)).all()


def enviar_solicitud(emisor_id, receptor_id):
    """Usa las reglas del dominio (GestorAmistades) para decidir si se puede enviar.
    Devuelve la Solicitud guardada, o None si no se podía enviar."""
    solicitud = GestorAmistades(obtener_todas()).enviar_solicitud(emisor_id, receptor_id)
    if solicitud is not None:
        with Session() as sesion:
            sesion.add(
                SolicitudTabla(
                    emisor_id=solicitud.emisor_id, receptor_id=solicitud.receptor_id, estado=solicitud.estado
                )
            )
            sesion.commit()
    return solicitud


def _responder(solicitud_id, usuario_id, nuevo_estado):
    """Solo el receptor puede responder, y solo si la solicitud sigue pendiente. Devuelve True si se actualizó."""
    with Session() as sesion:
        consulta = (
            update(SolicitudTabla)
            .where(
                SolicitudTabla.id == solicitud_id,
                SolicitudTabla.receptor_id == usuario_id,
                SolicitudTabla.estado == PENDIENTE,
            )
            .values(estado=nuevo_estado)
        )
        resultado = sesion.execute(consulta)
        sesion.commit()
        return resultado.rowcount == 1


def aceptar_solicitud(solicitud_id, usuario_id):
    return _responder(solicitud_id, usuario_id, ACEPTADA)


def rechazar_solicitud(solicitud_id, usuario_id):
    return _responder(solicitud_id, usuario_id, RECHAZADA)


def eliminar_amigo(usuario_id, amigo_id):
    with Session() as sesion:
        consulta = (
            update(SolicitudTabla)
            .where(
                SolicitudTabla.estado == ACEPTADA,
                ((SolicitudTabla.emisor_id == usuario_id) & (SolicitudTabla.receptor_id == amigo_id))
                | ((SolicitudTabla.emisor_id == amigo_id) & (SolicitudTabla.receptor_id == usuario_id)),
            )
            .values(estado=ELIMINADA)
        )
        resultado = sesion.execute(consulta)
        sesion.commit()
        return resultado.rowcount >= 1


def obtener_recibidas(usuario_id):
    """Solicitudes pendientes que recibió el usuario. Devuelve filas (solicitud, emisor)."""
    with Session() as sesion:
        consulta = (
            select(SolicitudTabla, UsuarioTabla)
            .join(UsuarioTabla, UsuarioTabla.id == SolicitudTabla.emisor_id)
            .where(
                UsuarioTabla.activo.is_(True),
                SolicitudTabla.receptor_id == usuario_id,
                SolicitudTabla.estado == PENDIENTE,
            )
        )
        return sesion.execute(consulta).all()


def obtener_amigos(usuario_id):
    """Amigos activos del usuario (filas de UsuarioTabla), ordenados por nombre."""
    with Session() as sesion:
        # El amigo es "el otro" de la solicitud: si el usuario la envió, el receptor; si no, el emisor.
        otro_id = case(
            (SolicitudTabla.emisor_id == usuario_id, SolicitudTabla.receptor_id), else_=SolicitudTabla.emisor_id
        )
        consulta = (
            select(UsuarioTabla)
            .join(SolicitudTabla, UsuarioTabla.id == otro_id)
            .where(
                UsuarioTabla.activo.is_(True),
                SolicitudTabla.estado == ACEPTADA,
                (SolicitudTabla.emisor_id == usuario_id) | (SolicitudTabla.receptor_id == usuario_id),
            )
            .order_by(UsuarioTabla.nombre)
        )
        return sesion.scalars(consulta).all()


def obtener_ids_de_amigos(usuario_id):
    return [amigo.id for amigo in obtener_amigos(usuario_id)]
