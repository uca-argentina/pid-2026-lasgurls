from datetime import datetime
from dominio.modulo_utilidades.parseo_hora_fecha import parsear_horario
from dominio.modulo_utilidades.validaciones_evento import (
    validar_evento,
    validar_que_no_empiece_en_el_pasado,
    validar_que_pueda_mostrar_detalle,
)
from dominio.ubicacion import Ubicacion


class Agenda:
    """Evento personal de un usuario (no tiene invitados)."""

    def __init__(
        self,
        usuario_id,
        fecha,
        titulo,
        hora_inicio,
        hora_fin,
        ahora=None,
        categoria_id=None,
        visibilidad="ocupado",
        comparte_detalles=True,
        ubicacion="",
    ):
        self.usuario_id = usuario_id
        self.categoria_id = categoria_id
        self.fecha, self.hora_inicio, self.hora_fin = parsear_horario(fecha, hora_inicio, hora_fin)
        self.titulo = titulo
        self.visibilidad = visibilidad
        self.ubicacion = Ubicacion(ubicacion).texto

        validar_evento(self.fecha, self.hora_inicio, self.hora_fin, self.titulo, self.usuario_id, self.visibilidad)
        validar_que_pueda_mostrar_detalle(self.visibilidad, comparte_detalles)
        validar_que_no_empiece_en_el_pasado(self.fecha, self.hora_inicio, ahora or datetime.now(), "El evento")

    def a_diccionario(self):
        return {
            "usuario_id": self.usuario_id,
            "titulo": self.titulo,
            "fecha": self.fecha.isoformat(),
            "hora_inicio": self.hora_inicio.isoformat(),
            "hora_fin": self.hora_fin.isoformat(),
            "visibilidad": self.visibilidad,
        }
