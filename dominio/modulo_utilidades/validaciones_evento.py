"""Validaciones que comparten los eventos personales (Agenda), las juntadas, las reprogramaciones y las encuestas."""

from datetime import datetime

VISIBILIDADES_VALIDAS = ("detalle", "ocupado", "oculto")


def validar_horario_distinto(hora_inicio, hora_fin):
    if hora_inicio == hora_fin:
        raise ValueError("La hora de inicio y la de finalización no pueden ser iguales")


def validar_evento(fecha, hora_inicio, hora_fin, titulo, responsable, visibilidad):
    if not responsable:
        raise ValueError("El campo responsable no puede estar vacío")
    if not titulo:
        raise ValueError("El campo título no puede estar vacío")
    if not fecha:
        raise ValueError("El campo fecha no puede estar vacío")
    validar_horario_distinto(hora_inicio, hora_fin)
    if visibilidad not in VISIBILIDADES_VALIDAS:
        raise ValueError("La visibilidad tiene que ser: detalle, ocupado u oculto")


def validar_que_no_empiece_en_el_pasado(fecha, hora_inicio, ahora, nombre):
    """nombre es el sujeto del mensaje de error, por ejemplo "La juntada" o "El evento"."""
    if datetime.combine(fecha, hora_inicio) < ahora.replace(second=0, microsecond=0):
        raise ValueError(f"{nombre} no puede empezar en un horario que ya pasó")


def validar_que_pueda_mostrar_detalle(visibilidad, comparte_detalles):
    if visibilidad == "detalle" and not comparte_detalles:
        raise ValueError("Para mostrar el título activá «Compartir detalles» en Mi perfil")
