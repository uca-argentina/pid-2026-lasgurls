from decimal import Decimal, InvalidOperation

LARGO_MAXIMO = 60
CENTAVO = Decimal("0.01")


def leer_monto(valor):
    """Convierte un texto como "1500,50" en Decimal("1500.50"). Acepta coma o punto y hasta 2 decimales."""
    try:
        monto = Decimal(str(valor).strip().replace(",", "."))
    except InvalidOperation:
        raise ValueError("El monto tiene que ser un numero")
    if not monto.is_finite():
        raise ValueError("El monto tiene que ser un numero")
    if monto <= 0:
        raise ValueError("El monto tiene que ser mayor a 0")
    if monto != monto.quantize(CENTAVO):
        raise ValueError("El monto puede tener hasta 2 decimales")
    return monto.quantize(CENTAVO)


class Gasto:
    """Gasto de una juntada: quién pagó, cuánto, y cómo se reparte entre los participantes.

    self.reparto es un diccionario {usuario_id: Decimal} con lo que le toca pagar a cada uno.
    Si partes es None se divide en partes iguales; si no, partes es {usuario_id: "monto"}.
    """

    def __init__(self, juntada_id, creador_id, pagador_id, descripcion, monto, participantes_ids, partes=None):
        self.juntada_id = juntada_id
        self.creador_id = creador_id
        self.pagador_id = pagador_id
        self.descripcion = (descripcion or "").strip()
        self.validar_descripcion()
        self.monto = leer_monto(monto)
        self.participantes_ids = list(participantes_ids or [])
        self.validar_participantes()
        if partes is None:
            self.reparto = self.repartir_en_partes_iguales()
        else:
            self.reparto = self.repartir_personalizado(partes)

    def validar_descripcion(self):
        if not self.descripcion:
            raise ValueError("El gasto tiene que tener una descripcion")
        if len(self.descripcion) > LARGO_MAXIMO:
            raise ValueError(f"La descripcion puede tener hasta {LARGO_MAXIMO} caracteres")

    def validar_participantes(self):
        if not self.participantes_ids:
            raise ValueError("Elegi al menos una persona para dividir el gasto")
        if len(set(self.participantes_ids)) != len(self.participantes_ids):
            raise ValueError("Hay personas repetidas en la division")

    def repartir_en_partes_iguales(self):
        cantidad = len(self.participantes_ids)
        parte = (self.monto / cantidad).quantize(CENTAVO, rounding="ROUND_DOWN")
        reparto = {usuario_id: parte for usuario_id in self.participantes_ids}
        # Los centavos que sobran del redondeo se los lleva el primero
        reparto[self.participantes_ids[0]] += self.monto - parte * cantidad
        return reparto

    def repartir_personalizado(self, partes):
        if set(partes) != set(self.participantes_ids):
            raise ValueError("Las partes tienen que ser de las mismas personas que dividen el gasto")
        reparto = {}
        for usuario_id in self.participantes_ids:
            try:
                reparto[usuario_id] = leer_monto(partes[usuario_id])
            except ValueError:
                raise ValueError("Cada parte tiene que ser un monto mayor a 0 con hasta 2 decimales")
        if sum(reparto.values()) != self.monto:
            raise ValueError("Las partes tienen que sumar el total del gasto")
        return reparto
