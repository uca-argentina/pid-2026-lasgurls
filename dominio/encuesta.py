from datetime import datetime
from dominio.modulo_utilidades.parseo_hora_fecha import parsear_horario
from dominio.modulo_utilidades.validaciones_evento import validar_horario_distinto, validar_que_no_empiece_en_el_pasado
from dominio.ubicacion import Ubicacion
from dominio.juntada.recurrencia import Recurrencia, un_anio_despues

MINIMO_OPCIONES = 2
MAXIMO_OPCIONES = 5
ABIERTA = "abierta"
CERRADA = "cerrada"


class OpcionEncuesta:
    """Una fecha y horario posible para la juntada."""

    def __init__(self, fecha, hora_inicio, hora_fin, ahora=None):
        self.fecha, self.hora_inicio, self.hora_fin = parsear_horario(fecha, hora_inicio, hora_fin)
        validar_horario_distinto(self.hora_inicio, self.hora_fin)
        validar_que_no_empiece_en_el_pasado(
            self.fecha, self.hora_inicio, ahora or datetime.now(), "Una opción de la encuesta"
        )

    @classmethod
    def desde_datos(cls, fecha, hora_inicio, hora_fin):
        """Reconstruye una opción ya guardada (fecha y horas ya parseadas), sin validar."""
        opcion = cls.__new__(cls)
        opcion.fecha, opcion.hora_inicio, opcion.hora_fin = fecha, hora_inicio, hora_fin
        return opcion

    def clave(self):
        return (self.fecha, self.hora_inicio, self.hora_fin)


class Encuesta:
    """Encuesta de fecha: el organizador propone opciones, los invitados votan y al confirmar se crea la juntada.

    Las opciones se identifican por su índice en la lista self.opciones.
    """

    def __init__(self, organizador_id, titulo, opciones, invitados_ids, ahora=None, ubicacion="", repeticion=None):
        """opciones: lista de tuplas (fecha "DD/MM/AAAA", hora_inicio "HH:MM", hora_fin "HH:MM")."""
        if not organizador_id:
            raise ValueError("El campo organizador no puede estar vacío")
        if not titulo or not titulo.strip():
            raise ValueError("El campo título no puede estar vacío")
        self.organizador_id = organizador_id
        self.titulo = titulo.strip()
        self.invitados_ids = self._validar_invitados(organizador_id, invitados_ids)
        self.opciones = self._validar_opciones(opciones, ahora)
        self.ubicacion = Ubicacion(ubicacion).texto
        if repeticion not in (None, "semanal"):
            raise ValueError("La encuesta solo se puede repetir todas las semanas")
        self.repeticion = repeticion
        self.votos = {}  # usuario_id -> set de índices de opciones
        self.estado = ABIERTA
        self.opcion_confirmada = None

    @classmethod
    def desde_datos(cls, organizador_id, titulo, opciones, invitados_ids, votos, estado, ubicacion="", repeticion=None):
        """Reconstruye una encuesta ya guardada (opciones: lista de OpcionEncuesta; votos: {usuario_id: {índices}})."""
        encuesta = cls.__new__(cls)
        encuesta.organizador_id = organizador_id
        encuesta.titulo = titulo
        encuesta.invitados_ids = list(invitados_ids)
        encuesta.opciones = list(opciones)
        encuesta.votos = {usuario_id: set(indices) for usuario_id, indices in votos.items()}
        encuesta.estado = estado
        encuesta.opcion_confirmada = None
        encuesta.ubicacion = ubicacion or ""
        encuesta.repeticion = repeticion
        return encuesta

    @staticmethod
    def _validar_invitados(organizador_id, invitados_ids):
        invitados_ids = list(dict.fromkeys(invitados_ids or []))
        if not invitados_ids:
            raise ValueError("La encuesta debe tener al menos un invitado")
        if organizador_id in invitados_ids:
            raise ValueError("El organizador no puede invitarse a sí mismo")
        return invitados_ids

    @staticmethod
    def _validar_opciones(opciones, ahora):
        opciones = opciones or []
        if len(opciones) < MINIMO_OPCIONES:
            raise ValueError(f"La encuesta debe tener al menos {MINIMO_OPCIONES} opciones")
        if len(opciones) > MAXIMO_OPCIONES:
            raise ValueError(f"La encuesta puede tener como máximo {MAXIMO_OPCIONES} opciones")
        ahora = ahora or datetime.now()
        creadas = [OpcionEncuesta(fecha, hora_inicio, hora_fin, ahora) for fecha, hora_inicio, hora_fin in opciones]
        if len({opcion.clave() for opcion in creadas}) != len(creadas):
            raise ValueError("Hay opciones repetidas en la encuesta")
        return creadas

    def _validar_abierta(self):
        if self.estado != ABIERTA:
            raise ValueError("La encuesta ya está cerrada")

    def _validar_organizador(self, usuario_id):
        if usuario_id != self.organizador_id:
            raise ValueError("Solo el organizador puede hacer esto")

    def participa(self, usuario_id):
        return usuario_id == self.organizador_id or usuario_id in self.invitados_ids

    def participantes_ids(self):
        return [self.organizador_id] + self.invitados_ids

    def votar(self, usuario_id, indices_de_opciones):
        """Reemplaza el voto anterior del usuario por las opciones indicadas."""
        self._validar_abierta()
        if not self.participa(usuario_id):
            raise ValueError("Solo el organizador y los invitados pueden votar")
        indices = set(indices_de_opciones or [])
        if not indices:
            raise ValueError("Tenés que elegir al menos una opción")
        if any(indice < 0 or indice >= len(self.opciones) for indice in indices):
            raise ValueError("Opción inexistente")
        self.votos[usuario_id] = indices

    def cantidad_de_votos(self, indice):
        return sum(1 for marcadas in self.votos.values() if indice in marcadas)

    def resultados(self):
        return [self.cantidad_de_votos(indice) for indice in range(len(self.opciones))]

    def opciones_ganadoras(self):
        """Índices de las opciones más votadas (varias si hay empate; vacío si nadie votó)."""
        resultados = self.resultados()
        maximo = max(resultados)
        if maximo == 0:
            return []
        return [indice for indice, votos in enumerate(resultados) if votos == maximo]

    def cerrar(self, usuario_id):
        self._validar_organizador(usuario_id)
        self._validar_abierta()
        self.estado = CERRADA

    def confirmar(self, usuario_id, indice):
        """Cierra la encuesta eligiendo una opción entre las más votadas. Devuelve la OpcionEncuesta."""
        self._validar_organizador(usuario_id)
        self._validar_abierta()
        ganadoras = self.opciones_ganadoras()
        if not ganadoras:
            raise ValueError("No se puede confirmar una opción sin votos")
        if indice not in ganadoras:
            raise ValueError("Solo se puede confirmar una de las opciones más votadas")
        self.estado = CERRADA
        self.opcion_confirmada = self.opciones[indice]
        return self.opcion_confirmada

    def recurrencia_de(self, opcion):
        if self.repeticion is None:
            return None
        return Recurrencia(self.repeticion, un_anio_despues(opcion.fecha).strftime("%d/%m/%Y"))
