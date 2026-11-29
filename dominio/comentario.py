LARGO_MAXIMO = 500


class Comentario:
    def __init__(self, juntada_id, usuario_id, texto):
        self.juntada_id = juntada_id
        self.usuario_id = usuario_id
        self.texto = (texto or "").strip()
        self.validar()

    def validar(self):
        if not self.texto:
            raise ValueError("El comentario no puede estar vacio")
        if len(self.texto) > LARGO_MAXIMO:
            raise ValueError(f"El comentario puede tener hasta {LARGO_MAXIMO} caracteres")
