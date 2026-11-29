from sqlalchemy import Column, Integer, String, ForeignKey
from base_datos.usuario_tabla import Base


class GrupoTabla(Base):
    __tablename__ = "grupos"

    # El primer argumento de Column es el nombre real de la columna en la base (se dejó como estaba).
    id = Column(Integer, primary_key=True)
    creador_id = Column("creadorID", Integer, ForeignKey("usuarios.id"), nullable=False)
    nombre = Column(String(30), nullable=False)
