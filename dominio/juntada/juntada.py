from datetime import datetime
from dominio.modulo_utilidades.parseo_hora_fecha import parsear_horario
from dominio.modulo_utilidades.validaciones_evento import (
    validar_evento,
    validar_que_no_empiece_en_el_pasado,
    validar_que_pueda_mostrar_detalle,
)
from dominio.ubicacion import Ubicacion

def validar_cantidad_elemento(cantidad_elemento):
    if cantidad_elemento is not None and cantidad_elemento<0:
        raise ValueError("La cantidad debe ser positiva")
    if cantidad_elemento is None:
        raise ValueError("La cantidad no puede ser vacia")
    return cantidad_elemento


class Juntada:
    """Encuentro que organiza un usuario e invita a sus amigos. Si tiene recurrencia, se repite en varias fechas."""

    def __init__(
        self,
        organizador_id,
        fecha,
        titulo,
        hora_inicio,
        hora_fin,
        invitados_ids,
        ahora=None,
        categoria_id=None,
        visibilidad="ocupado",
        comparte_detalles=True,
        recurrencia=None,
        ubicacion="",
        descripcion="No hay elementos para llevar",
        cantidad_elemento=None,
    ):
        self.organizador_id = organizador_id
        self.categoria_id = categoria_id
        self.fecha, self.hora_inicio, self.hora_fin = parsear_horario(fecha, hora_inicio, hora_fin)
        self.titulo = titulo
        self.invitados_ids = invitados_ids
        self.visibilidad = visibilidad
        self.ubicacion = Ubicacion(ubicacion).texto
        self.descripcion= descripcion
        self.cantidad_elemento= validar_cantidad_elemento(cantidad_elemento)

        validar_evento(self.fecha, self.hora_inicio, self.hora_fin, self.titulo, self.organizador_id, self.visibilidad)
        self.validar_invitados()
        validar_que_pueda_mostrar_detalle(self.visibilidad, comparte_detalles)
        validar_que_no_empiece_en_el_pasado(self.fecha, self.hora_inicio, ahora or datetime.now(), "La juntada")

        self.recurrencia = recurrencia
        self.fechas = recurrencia.fechas_desde(self.fecha) if recurrencia else [self.fecha]
        
    

    def validar_invitados(self):
        if not self.invitados_ids:
            raise ValueError("La juntada debe tener al menos un invitado")
        if self.organizador_id in self.invitados_ids:
            raise ValueError("El organizador no puede invitarse a sí mismo")

    def a_diccionario(self):
        return {
            "organizador_id": self.organizador_id,
            "titulo": self.titulo,
            "fecha": self.fecha.isoformat(),
            "hora_inicio": self.hora_inicio.isoformat(),
            "hora_fin": self.hora_fin.isoformat(),
            "invitados_ids": self.invitados_ids,
            "visibilidad": self.visibilidad,
        }
