LARGO_MAXIMO = 30


class Grupo:
    """Grupo de amigos que arma un usuario para invitarlos juntos a una juntada."""

    def __init__(self, creador_id, nombre, miembros_ids):
        self.creador_id = creador_id
        self.nombre = (nombre or "").strip()
        self.miembros_ids = miembros_ids or []
        self.validar()

    def validar(self):
        if not self.nombre:
            raise ValueError("El grupo tiene que tener un nombre")
        if len(self.nombre) > LARGO_MAXIMO:
            raise ValueError(f"El nombre del grupo puede tener hasta {LARGO_MAXIMO} caracteres")
        if not self.miembros_ids:
            raise ValueError("El grupo tiene que tener al menos un amigo")
        if self.creador_id in self.miembros_ids:
            raise ValueError("No podes estar en tu propio grupo")
