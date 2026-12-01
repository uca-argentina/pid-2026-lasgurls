from sqlalchemy import Column, Integer, Numeric, DateTime, ForeignKey
from base_datos.usuario_tabla import Base


class PagoDeudaTabla(Base):
    __tablename__ = "pagos_deuda"

    # El primer argumento de Column es el nombre real de la columna en la base (se dejó como estaba).
    id = Column(Integer, primary_key=True)
    juntada_id = Column("juntadaID", Integer, ForeignKey("juntadas.id"), nullable=False)
    deudor_id = Column("deudorID", Integer, ForeignKey("usuarios.id"), nullable=False)
    acreedor_id = Column("acreedorID", Integer, ForeignKey("usuarios.id"), nullable=False)
    registrado_por_id = Column("registradoPorID", Integer, ForeignKey("usuarios.id"), nullable=False)
    monto = Column(Numeric(12, 2), nullable=False)
    fecha_hora = Column("fechaHora", DateTime, nullable=False)
