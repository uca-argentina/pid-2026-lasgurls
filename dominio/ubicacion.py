from urllib.parse import quote_plus

LARGO_MAXIMO = 120


class Ubicacion:
    """Lugar de un evento, escrito como texto libre. Arma los links de Google Maps."""

    def __init__(self, texto):
        self.texto = (texto or "").strip()
        self.validar()

    def validar(self):
        if len(self.texto) > LARGO_MAXIMO:
            raise ValueError(f"El lugar puede tener hasta {LARGO_MAXIMO} caracteres")

    def enlace_mapa(self):
        if not self.texto:
            return None
        return "https://www.google.com/maps/search/?api=1&query=" + quote_plus(self.texto)

    def enlace_embebido(self):
        if not self.texto:
            return None
        return "https://maps.google.com/maps?q=" + quote_plus(self.texto) + "&z=15&output=embed"
