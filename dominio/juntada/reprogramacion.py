from datetime import datetime
from dominio.modulo_utilidades.parseo_hora_fecha import parsear_horario
from dominio.modulo_utilidades.validaciones_evento import validar_horario_distinto, validar_que_no_empiece_en_el_pasado


class Reprogramacion:
    """Nueva fecha y horario para una juntada que ya existe."""

    def __init__(self, fecha, hora_inicio, hora_fin, ahora=None):
        self.fecha, self.hora_inicio, self.hora_fin = parsear_horario(fecha, hora_inicio, hora_fin)
        validar_horario_distinto(self.hora_inicio, self.hora_fin)
        validar_que_no_empiece_en_el_pasado(self.fecha, self.hora_inicio, ahora or datetime.now(), "La juntada")

    def validar_que_cambie(self, fecha, hora_inicio, hora_fin):
        if (self.fecha, self.hora_inicio, self.hora_fin) == (fecha, hora_inicio, hora_fin):
            raise ValueError("Elegí una fecha u horario distinto al actual")
