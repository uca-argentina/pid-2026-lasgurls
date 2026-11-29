from sqlalchemy import Column, Integer, Numeric, ForeignKey
from base_datos.usuario_tabla import Base


class GastoPartesTabla(Base):
    __tablename__ = "gasto_partes"

    # El primer argumento de Column es el nombre real de la columna en la base (se dejó como estaba).
    id = Column(Integer, primary_key=True)
    gasto_id = Column("gastoID", Integer, ForeignKey("gastos.id"), nullable=False)
    usuario_id = Column("usuarioID", Integer, ForeignKey("usuarios.id"), nullable=False)
    monto = Column(Numeric(12, 2), nullable=False)
