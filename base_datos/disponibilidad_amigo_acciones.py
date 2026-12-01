from datetime import timedelta
from sqlalchemy import select, union_all, true
from base_datos.configuracion import Session
from base_datos.agenda_tabla import AgendaTabla
from base_datos.juntada_tabla import JuntadaTabla
from base_datos.juntada_invitados_tabla import JuntadaInvitadosTabla
from base_datos.usuario_tabla import UsuarioTabla
from base_datos.solicitud_acciones import obtener_ids_de_amigos
from dominio.modulo_utilidades.rango_horario import rango_del_evento


def obtener_disponibilidad(usuario_solicitante_id, amigos_ids, desde, hasta, excluir_juntada_id=None):
    if not set(amigos_ids).issubset(obtener_ids_de_amigos(usuario_solicitante_id)):
        raise ValueError("Solo podés ver la disponibilidad de tus amigos")

    usuarios_ids = [usuario_solicitante_id, *amigos_ids]
    fechas = (desde - timedelta(days=1), hasta)

    agenda = select(
        AgendaTabla.usuario_id,
        AgendaTabla.fecha,
        AgendaTabla.hora_inicio,
        AgendaTabla.hora_fin,
        AgendaTabla.titulo,
        AgendaTabla.visibilidad,
    ).where(AgendaTabla.usuario_id.in_(usuarios_ids), AgendaTabla.fecha.between(*fechas))

    organizadas = select(
        JuntadaTabla.organizador_id,
        JuntadaTabla.fecha,
        JuntadaTabla.hora_inicio,
        JuntadaTabla.hora_fin,
        JuntadaTabla.titulo,
        JuntadaTabla.visibilidad,
    ).where(
        JuntadaTabla.organizador_id.in_(usuarios_ids),
        JuntadaTabla.fecha.between(*fechas),
        JuntadaTabla.id != excluir_juntada_id if excluir_juntada_id else true(),
    )

    confirmadas = (
        select(
            JuntadaInvitadosTabla.usuario_id,
            JuntadaTabla.fecha,
            JuntadaTabla.hora_inicio,
            JuntadaTabla.hora_fin,
            JuntadaTabla.titulo,
            JuntadaTabla.visibilidad,
        )
        .join(JuntadaTabla, JuntadaTabla.id == JuntadaInvitadosTabla.juntada_id)
        .where(
            JuntadaInvitadosTabla.usuario_id.in_(usuarios_ids),
            JuntadaInvitadosTabla.estado == "Si",
            JuntadaTabla.fecha.between(*fechas),
            JuntadaTabla.id != excluir_juntada_id if excluir_juntada_id else true(),
        )
    )

    with Session() as sesion:
        filas = sesion.execute(union_all(agenda, organizadas, confirmadas)).all()

        consulta_autorizacion = select(UsuarioTabla.id, UsuarioTabla.compartir_disponibilidad).where(
            UsuarioTabla.id.in_(usuarios_ids)
        )
        autorizacion = dict(sesion.execute(consulta_autorizacion).all())

    ocupados = {usuario_id: [] for usuario_id in usuarios_ids}
    for usuario_id, fecha, hora_inicio, hora_fin, titulo, visibilidad in filas:
        es_propio = usuario_id == usuario_solicitante_id
        if visibilidad == "oculto" and not es_propio:
            continue

        inicio, fin = rango_del_evento(fecha, hora_inicio, hora_fin)
        bloque = {"inicio": inicio, "fin": fin}

        if es_propio or (visibilidad == "detalle" and autorizacion.get(usuario_id, True)):
            bloque["titulo"] = titulo

        ocupados[usuario_id].append(bloque)

    return ocupados
