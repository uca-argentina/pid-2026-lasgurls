from sqlalchemy import Column, Integer, ForeignKey
from base_datos.usuario_tabla import Base


class GrupoMiembrosTabla(Base):
    __tablename__ = "grupo_miembros"

    # El primer argumento de Column es el nombre real de la columna en la base (se dejó como estaba).
    id = Column(Integer, primary_key=True)
    grupo_id = Column("grupoID", Integer, ForeignKey("grupos.id"), nullable=False)
    usuario_id = Column("usuarioID", Integer, ForeignKey("usuarios.id"), nullable=False)
