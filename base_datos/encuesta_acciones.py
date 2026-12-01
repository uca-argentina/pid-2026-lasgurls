from sqlalchemy import select, delete, or_
from base_datos.configuracion import Session
from base_datos.encuesta_tabla import (
    EncuestaTabla,
    EncuestaOpcionTabla,
    EncuestaInvitadoTabla,
    EncuestaVotoTabla,
    EncuestaOcultaTabla,
)
from base_datos.juntada_tabla import JuntadaTabla
from base_datos.juntada_acciones import agregar_juntada
from base_datos.notificacion_acciones import notificar, nombre_de_usuario, resaltar
from base_datos.usuario_tabla import UsuarioTabla
from dominio.encuesta import Encuesta, OpcionEncuesta, ABIERTA
from dominio.juntada.juntada import Juntada
from dominio.juntada.recurrencia import texto_de_repeticion

# Orden en que se muestran las encuestas en el inicio
ORDEN_DE_SITUACION = {"votar": 0, "abierta": 1, "confirmada": 2, "cancelada": 3}


def crear(encuesta, ahora):
    """Guarda la encuesta (ya validada) con sus opciones e invitados y avisa a los invitados. Devuelve el id."""
    with Session() as sesion:
        fila = EncuestaTabla(
            organizador_id=encuesta.organizador_id,
            titulo=encuesta.titulo,
            estado=encuesta.estado,
            fecha_creacion=ahora,
            ubicacion=encuesta.ubicacion or None,
            repeticion=encuesta.repeticion,
        )
        sesion.add(fila)
        sesion.flush()  # para que fila.id tenga valor
        for opcion in encuesta.opciones:
            sesion.add(
                EncuestaOpcionTabla(
                    encuesta_id=fila.id, fecha=opcion.fecha, hora_inicio=opcion.hora_inicio, hora_fin=opcion.hora_fin
                )
            )
        for usuario_id in encuesta.invitados_ids:
            sesion.add(EncuestaInvitadoTabla(encuesta_id=fila.id, usuario_id=usuario_id))
        texto = (
            f"{nombre_de_usuario(sesion, encuesta.organizador_id)} armó la encuesta {resaltar(encuesta.titulo)}: "
            "votá cuándo te queda mejor"
        )
        notificar(sesion, encuesta.invitados_ids, "encuesta", texto, ahora, encuesta_id=fila.id)
        sesion.commit()
        return fila.id


def _cargar(sesion, encuesta_id):
    """Lee la encuesta de la base y arma el objeto del dominio.

    Devuelve (fila, opciones_filas, encuesta) o None si no existe.
    Los índices de las opciones del dominio siguen el orden de opciones_filas.
    """
    fila = sesion.get(EncuestaTabla, encuesta_id)
    if fila is None:
        return None
    opciones = sesion.scalars(
        select(EncuestaOpcionTabla)
        .where(EncuestaOpcionTabla.encuesta_id == encuesta_id)
        .order_by(EncuestaOpcionTabla.id)
    ).all()
    invitados_ids = sesion.scalars(
        select(EncuestaInvitadoTabla.usuario_id).where(EncuestaInvitadoTabla.encuesta_id == encuesta_id)
    ).all()
    indice_de = {opcion.id: indice for indice, opcion in enumerate(opciones)}
    votos = {}
    filas_votos = sesion.execute(
        select(EncuestaVotoTabla.usuario_id, EncuestaVotoTabla.opcion_id).where(
            EncuestaVotoTabla.opcion_id.in_(indice_de.keys())
        )
    ).all()
    for usuario_id, opcion_id in filas_votos:
        votos.setdefault(usuario_id, set()).add(indice_de[opcion_id])
    encuesta = Encuesta.desde_datos(
        fila.organizador_id,
        fila.titulo,
        [OpcionEncuesta.desde_datos(opcion.fecha, opcion.hora_inicio, opcion.hora_fin) for opcion in opciones],
        invitados_ids,
        votos,
        fila.estado,
        fila.ubicacion,
        fila.repeticion,
    )
    return fila, opciones, encuesta


def _cargar_existente(sesion, encuesta_id):
    """Igual que _cargar, pero lanza ValueError si la encuesta no existe."""
    cargada = _cargar(sesion, encuesta_id)
    if cargada is None:
        raise ValueError("La encuesta no existe")
    return cargada


def _indice_de_opcion(opciones, opcion_id):
    ids = [opcion.id for opcion in opciones]
    if opcion_id not in ids:
        raise ValueError("Opción inexistente")
    return ids.index(opcion_id)


def votar(encuesta_id, usuario_id, opciones_ids, ahora):
    """Reemplaza el voto del usuario. Lanza ValueError si no corresponde."""
    with Session() as sesion:
        _, opciones, encuesta = _cargar_existente(sesion, encuesta_id)
        indices = [_indice_de_opcion(opciones, opcion_id) for opcion_id in opciones_ids]
        encuesta.votar(usuario_id, indices)
        todas_las_opciones_ids = [opcion.id for opcion in opciones]
        sesion.execute(
            delete(EncuestaVotoTabla).where(
                EncuestaVotoTabla.usuario_id == usuario_id, EncuestaVotoTabla.opcion_id.in_(todas_las_opciones_ids)
            )
        )
        for opcion_id in set(opciones_ids):
            sesion.add(EncuestaVotoTabla(opcion_id=opcion_id, usuario_id=usuario_id))
        if usuario_id != encuesta.organizador_id:
            texto = f"{nombre_de_usuario(sesion, usuario_id)} votó en la encuesta {resaltar(encuesta.titulo)}"
            notificar(sesion, [encuesta.organizador_id], "voto", texto, ahora, encuesta_id=encuesta_id)
        sesion.commit()


def cerrar(encuesta_id, usuario_id, ahora):
    """Cierra la encuesta sin elegir fecha: no se hace la juntada, y se avisa a los invitados."""
    with Session() as sesion:
        fila, _, encuesta = _cargar_existente(sesion, encuesta_id)
        encuesta.cerrar(usuario_id)
        fila.estado = encuesta.estado
        texto = (
            f"{nombre_de_usuario(sesion, encuesta.organizador_id)} cerró la encuesta {resaltar(encuesta.titulo)} "
            "sin elegir fecha: la juntada se cancela"
        )
        notificar(sesion, encuesta.invitados_ids, "cancelacion", texto, ahora, encuesta_id=encuesta_id)
        sesion.commit()


def confirmar(encuesta_id, usuario_id, opcion_id, ahora):
    """Todo o nada: crea la juntada con los invitados, cierra la encuesta y avisa. Devuelve el id de la juntada."""
    with Session() as sesion:
        fila, opciones, encuesta = _cargar_existente(sesion, encuesta_id)
        elegida = encuesta.confirmar(usuario_id, _indice_de_opcion(opciones, opcion_id))
        juntada = Juntada(
            organizador_id=encuesta.organizador_id,
            fecha=elegida.fecha.strftime("%d/%m/%Y"),
            titulo=encuesta.titulo,
            hora_inicio=elegida.hora_inicio.strftime("%H:%M"),
            hora_fin=elegida.hora_fin.strftime("%H:%M"),
            invitados_ids=encuesta.invitados_ids,
            ahora=ahora,
            ubicacion=encuesta.ubicacion,
            recurrencia=encuesta.recurrencia_de(elegida),
        )
        juntada_fila = agregar_juntada(sesion, juntada)[0]
        fila.estado = encuesta.estado
        fila.juntada_id = juntada_fila.id
        repite = f" ({texto_de_repeticion(encuesta.repeticion, elegida.fecha).lower()})" if encuesta.repeticion else ""
        texto = (
            f"{nombre_de_usuario(sesion, encuesta.organizador_id)} confirmó {resaltar(encuesta.titulo)} "
            f"para el {elegida.fecha:%d/%m} a las {elegida.hora_inicio:%H:%M}{repite}"
        )
        notificar(sesion, encuesta.invitados_ids, "encuesta_confirmada", texto, ahora, juntada_fila)
        sesion.commit()
        return juntada_fila.id


def obtener_detalle(encuesta_id, usuario_id):
    """Datos para mostrar la encuesta, o None si no existe o el usuario no participa."""
    with Session() as sesion:
        cargada = _cargar(sesion, encuesta_id)
        if cargada is None:
            return None
        fila, opciones, encuesta = cargada
        if not encuesta.participa(usuario_id):
            return None
        participantes_ids = encuesta.participantes_ids()
        nombres = dict(
            sesion.execute(
                select(UsuarioTabla.id, UsuarioTabla.nombre).where(UsuarioTabla.id.in_(participantes_ids))
            ).all()
        )
        ganadoras = encuesta.opciones_ganadoras()
        return {
            "id": fila.id,
            "titulo": encuesta.titulo,
            "estado": encuesta.estado,
            "juntada_id": fila.juntada_id,
            "ubicacion": encuesta.ubicacion,
            "repeticion": encuesta.repeticion,
            "organizador_id": encuesta.organizador_id,
            "organizador": nombres.get(encuesta.organizador_id, ""),
            "es_organizador": usuario_id == encuesta.organizador_id,
            "participantes": [
                {
                    "id": participante_id,
                    "nombre": nombres.get(participante_id, ""),
                    "voto": participante_id in encuesta.votos,
                }
                for participante_id in participantes_ids
            ],
            "opciones": [
                {
                    "id": opcion.id,
                    "fecha": opcion.fecha,
                    "hora_inicio": opcion.hora_inicio,
                    "hora_fin": opcion.hora_fin,
                    "votos": encuesta.cantidad_de_votos(indice),
                    "votantes": [
                        nombres.get(participante_id, "")
                        for participante_id in participantes_ids
                        if indice in encuesta.votos.get(participante_id, set())
                    ],
                    "marcada": indice in encuesta.votos.get(usuario_id, set()),
                    "ganadora": indice in ganadoras,
                }
                for indice, opcion in enumerate(opciones)
            ],
        }


def obtener_de_usuario(usuario_id):
    """Resúmenes de las encuestas que organiza o a las que está invitado el usuario (menos las que ocultó)."""
    with Session() as sesion:
        ocultas = select(EncuestaOcultaTabla.encuesta_id).where(EncuestaOcultaTabla.usuario_id == usuario_id)
        invitado_en = select(EncuestaInvitadoTabla.encuesta_id).where(EncuestaInvitadoTabla.usuario_id == usuario_id)
        consulta = (
            select(EncuestaTabla.id)
            .where(
                or_(EncuestaTabla.organizador_id == usuario_id, EncuestaTabla.id.in_(invitado_en)),
                EncuestaTabla.id.not_in(ocultas),
            )
            .order_by(EncuestaTabla.fecha_creacion.desc(), EncuestaTabla.id.desc())
        )
        resumenes = [_resumen(sesion, encuesta_id, usuario_id) for encuesta_id in sesion.scalars(consulta).all()]
    resumenes.sort(key=lambda resumen: ORDEN_DE_SITUACION[resumen["situacion"]])
    return resumenes


def _resumen(sesion, encuesta_id, usuario_id):
    fila, opciones, encuesta = _cargar(sesion, encuesta_id)
    participantes_ids = encuesta.participantes_ids()
    organizador = sesion.get(UsuarioTabla, encuesta.organizador_id)
    juntada = sesion.get(JuntadaTabla, fila.juntada_id) if fila.juntada_id else None
    if encuesta.estado == ABIERTA:
        situacion = "abierta" if usuario_id in encuesta.votos else "votar"
    else:
        situacion = "confirmada" if juntada is not None else "cancelada"
    return {
        "id": fila.id,
        "titulo": encuesta.titulo,
        "situacion": situacion,
        "organizador": organizador.nombre if organizador else "",
        "es_organizador": usuario_id == encuesta.organizador_id,
        "ubicacion": encuesta.ubicacion,
        "repeticion": encuesta.repeticion,
        "participantes": len(participantes_ids),
        "votaron": sum(1 for participante_id in participantes_ids if participante_id in encuesta.votos),
        "cantidad_opciones": len(opciones),
        "ganadoras": [
            {
                "fecha": opciones[indice].fecha,
                "hora_inicio": opciones[indice].hora_inicio,
                "hora_fin": opciones[indice].hora_fin,
                "votos": encuesta.cantidad_de_votos(indice),
            }
            for indice in encuesta.opciones_ganadoras()
        ],
        "juntada": juntada,
        "juntada_id": fila.juntada_id,
    }


def ocultar(encuesta_id, usuario_id):
    """Saca una encuesta cerrada del inicio del usuario (para los demás sigue apareciendo)."""
    with Session() as sesion:
        _, _, encuesta = _cargar_existente(sesion, encuesta_id)
        if not encuesta.participa(usuario_id):
            raise ValueError("No participás de esta encuesta")
        if encuesta.estado == ABIERTA:
            raise ValueError("No podés borrar una encuesta que todavía está abierta")
        ya_oculta = sesion.scalars(
            select(EncuestaOcultaTabla).where(
                EncuestaOcultaTabla.encuesta_id == encuesta_id, EncuestaOcultaTabla.usuario_id == usuario_id
            )
        ).first()
        if ya_oculta is None:
            sesion.add(EncuestaOcultaTabla(encuesta_id=encuesta_id, usuario_id=usuario_id))
        sesion.commit()
