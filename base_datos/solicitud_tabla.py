from sqlalchemy import Column, Integer, String, ForeignKey
from base_datos.usuario_tabla import Base


class SolicitudTabla(Base):
    __tablename__ = "solicitudes"

    # El primer argumento de Column es el nombre real de la columna en la base (se dejó como estaba).
    id = Column(Integer, primary_key=True)
    emisor_id = Column("emisorID", Integer, ForeignKey("usuarios.id"), nullable=False)
    receptor_id = Column("receptorID", Integer, ForeignKey("usuarios.id"), nullable=False)
    estado = Column(String(20), nullable=False, default="Pendiente")
