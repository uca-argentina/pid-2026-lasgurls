from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from base_datos.usuario_tabla import Base


class ComentarioTabla(Base):
    __tablename__ = "comentarios"

    # El primer argumento de Column es el nombre real de la columna en la base (se dejó como estaba).
    id = Column(Integer, primary_key=True)
    juntada_id = Column("juntadaID", Integer, ForeignKey("juntadas.id"), nullable=False)
    usuario_id = Column("usuarioID", Integer, ForeignKey("usuarios.id"), nullable=False)
    texto = Column(String(500), nullable=False)
    fecha_hora = Column("fechaHora", DateTime, nullable=False)
