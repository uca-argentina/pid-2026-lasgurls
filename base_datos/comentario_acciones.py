from sqlalchemy import select
from base_datos.configuracion import Session
from base_datos.comentario_tabla import ComentarioTabla
from base_datos.juntada_tabla import JuntadaTabla
from base_datos.juntada_invitados_tabla import JuntadaInvitadosTabla
from base_datos.usuario_tabla import UsuarioTabla
from base_datos.notificacion_acciones import notificar, nombre_de_usuario, participantes, resaltar

LARGO_DEL_RESUMEN = 80


def guardar(comentario, ahora):
    """Guarda el comentario y avisa al resto de los participantes. Devuelve False si el usuario no puede comentar."""
    with Session() as sesion:
        if not _puede_comentar(sesion, comentario.juntada_id, comentario.usuario_id):
            return False
        sesion.add(
            ComentarioTabla(
                juntada_id=comentario.juntada_id,
                usuario_id=comentario.usuario_id,
                texto=comentario.texto,
                fecha_hora=ahora,
            )
        )
        juntada = sesion.get(JuntadaTabla, comentario.juntada_id)
        destinatarios = [
            usuario_id for usuario_id in participantes(sesion, juntada) if usuario_id != comentario.usuario_id
        ]
        resumen = comentario.texto.replace("*", "")
        if len(resumen) > LARGO_DEL_RESUMEN:
            resumen = resumen[:LARGO_DEL_RESUMEN] + "…"
        texto = f"{nombre_de_usuario(sesion, comentario.usuario_id)} comentó en {resaltar(juntada.titulo)}: «{resumen}»"
        notificar(sesion, destinatarios, "comentario", texto, ahora, juntada)
        sesion.commit()
        return True


def _puede_comentar(sesion, juntada_id, usuario_id):
    """Pueden comentar el organizador y los invitados que no rechazaron."""
    juntada = sesion.get(JuntadaTabla, juntada_id)
    if juntada is None:
        return False
    if juntada.organizador_id == usuario_id:
        return True
    consulta = select(JuntadaInvitadosTabla).where(
        JuntadaInvitadosTabla.juntada_id == juntada_id,
        JuntadaInvitadosTabla.usuario_id == usuario_id,
        JuntadaInvitadosTabla.estado != "No",
    )
    return sesion.scalars(consulta).first() is not None


def obtener_de_juntadas(juntadas_ids):
    """Comentarios de varias juntadas, en orden. Devuelve filas (comentario, nombre_del_autor)."""
    if not juntadas_ids:
        return []
    with Session() as sesion:
        consulta = (
            select(ComentarioTabla, UsuarioTabla.nombre)
            .join(UsuarioTabla, UsuarioTabla.id == ComentarioTabla.usuario_id)
            .where(ComentarioTabla.juntada_id.in_(juntadas_ids))
            .order_by(ComentarioTabla.fecha_hora, ComentarioTabla.id)
        )
        return sesion.execute(consulta).all()
