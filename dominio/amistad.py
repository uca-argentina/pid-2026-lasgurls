PENDIENTE = "Pendiente"
ACEPTADA = "Aceptada"
RECHAZADA = "Rechazada"
ELIMINADA = "Eliminada"


class Solicitud:
    """Solicitud de amistad entre dos usuarios. Una solicitud Aceptada es una amistad."""

    def __init__(self, emisor_id, receptor_id):
        self.emisor_id = emisor_id
        self.receptor_id = receptor_id
        self.estado = PENDIENTE

    def puede_responder(self, usuario_id):
        return usuario_id == self.receptor_id and self.estado == PENDIENTE

    def aceptar(self, usuario_id):
        if self.puede_responder(usuario_id):
            self.estado = ACEPTADA

    def rechazar(self, usuario_id):
        if self.puede_responder(usuario_id):
            self.estado = RECHAZADA

    def eliminar(self, usuario_id):
        es_parte = usuario_id in (self.emisor_id, self.receptor_id)
        if es_parte and self.estado == ACEPTADA:
            self.estado = ELIMINADA

    def es_entre(self, primer_id, segundo_id):
        mismo_sentido = self.emisor_id == primer_id and self.receptor_id == segundo_id
        sentido_inverso = self.emisor_id == segundo_id and self.receptor_id == primer_id
        return mismo_sentido or sentido_inverso


class GestorAmistades:
    """Reglas sobre el conjunto de solicitudes: si se puede enviar una nueva, quiénes son amigos, etc."""

    def __init__(self, solicitudes=None):
        """solicitudes: filas de la base (con emisor_id, receptor_id y estado) para cargar el estado actual."""
        self.solicitudes = []
        for fila in solicitudes or []:
            solicitud = Solicitud(fila.emisor_id, fila.receptor_id)
            solicitud.estado = fila.estado
            self.solicitudes.append(solicitud)

    def _hay_solicitud(self, primer_id, segundo_id, estado):
        return any(
            solicitud.es_entre(primer_id, segundo_id) and solicitud.estado == estado for solicitud in self.solicitudes
        )

    def son_amigos(self, primer_id, segundo_id):
        return self._hay_solicitud(primer_id, segundo_id, ACEPTADA)

    def hay_solicitud_pendiente(self, emisor_id, receptor_id):
        return self._hay_solicitud(emisor_id, receptor_id, PENDIENTE)

    def puede_enviar(self, emisor_id, receptor_id):
        son_distintos = emisor_id != receptor_id
        return (
            son_distintos
            and not self.hay_solicitud_pendiente(emisor_id, receptor_id)
            and not self.son_amigos(emisor_id, receptor_id)
        )

    def enviar_solicitud(self, emisor_id, receptor_id):
        """Devuelve la Solicitud nueva, o None si no se puede enviar."""
        if not self.puede_enviar(emisor_id, receptor_id):
            return None
        solicitud = Solicitud(emisor_id, receptor_id)
        self.solicitudes.append(solicitud)
        return solicitud

    def solicitudes_recibidas(self, usuario_id):
        return [
            solicitud
            for solicitud in self.solicitudes
            if solicitud.receptor_id == usuario_id and solicitud.estado == PENDIENTE
        ]
