"""Cálculo de quién le debe a quién en una juntada.

Formatos que usan estas funciones:
    gastos: [{"pagador_id", "monto", "partes": [{"usuario_id", "monto"}]}]
    pagos:  [{"deudor_id", "acreedor_id", "monto"}]   (deudas que ya se saldaron)
"""

from decimal import Decimal

CERO = Decimal("0.00")


def _sumar(saldos, usuario_id, monto):
    saldos[usuario_id] = saldos.get(usuario_id, CERO) + monto


def calcular_saldos(gastos, pagos=()):
    """Saldo de cada persona: positivo = le deben, negativo = debe."""
    saldos = {}
    for gasto in gastos:
        _sumar(saldos, gasto["pagador_id"], gasto["monto"])
        for parte in gasto["partes"]:
            _sumar(saldos, parte["usuario_id"], -parte["monto"])
    for pago in pagos:
        _sumar(saldos, pago["deudor_id"], pago["monto"])
        _sumar(saldos, pago["acreedor_id"], -pago["monto"])
    return saldos


def simplificar(saldos):
    """Devuelve [(deudor_id, acreedor_id, monto)] con la menor cantidad de pagos posible."""

    def orden(par):
        return (-par[1], par[0])

    acreedores = sorted([[usuario_id, saldo] for usuario_id, saldo in saldos.items() if saldo > 0], key=orden)
    deudores = sorted([[usuario_id, -saldo] for usuario_id, saldo in saldos.items() if saldo < 0], key=orden)
    transferencias = []
    while acreedores and deudores:
        acreedor = acreedores[0]
        deudor = deudores[0]
        monto = min(acreedor[1], deudor[1])
        transferencias.append((deudor[0], acreedor[0], monto))
        acreedor[1] -= monto
        deudor[1] -= monto
        if acreedor[1] == 0:
            acreedores.pop(0)
        if deudor[1] == 0:
            deudores.pop(0)
        acreedores.sort(key=orden)
        deudores.sort(key=orden)
    return transferencias


def ajustar_pagos(gastos, pagos):
    """Cuando se borra un gasto, un pago ya registrado puede quedar más grande que la deuda real.
    Devuelve, para cada pago (en orden), el monto que sigue siendo válido (0 si ya no corresponde)."""
    saldos = calcular_saldos(gastos)
    ajustados = []
    for pago in pagos:
        deudor_id, acreedor_id = pago["deudor_id"], pago["acreedor_id"]
        monto = max(CERO, min(pago["monto"], -saldos.get(deudor_id, CERO), saldos.get(acreedor_id, CERO)))
        _sumar(saldos, deudor_id, monto)
        _sumar(saldos, acreedor_id, -monto)
        ajustados.append(monto)
    return ajustados
