from sqlalchemy import Column, Integer, String, Numeric, DateTime, ForeignKey
from base_datos.usuario_tabla import Base


class GastoTabla(Base):
    __tablename__ = "gastos"

    # El primer argumento de Column es el nombre real de la columna en la base (se dejó como estaba).
    id = Column(Integer, primary_key=True)
    juntada_id = Column("juntadaID", Integer, ForeignKey("juntadas.id"), nullable=False)
    creador_id = Column("creadorID", Integer, ForeignKey("usuarios.id"), nullable=False)
    pagador_id = Column("pagadorID", Integer, ForeignKey("usuarios.id"), nullable=False)
    descripcion = Column(String(60), nullable=False)
    monto = Column(Numeric(12, 2), nullable=False)
    fecha_hora = Column("fechaHora", DateTime, nullable=False)
