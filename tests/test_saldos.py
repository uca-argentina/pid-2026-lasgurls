from decimal import Decimal
from dominio.saldos import calcular_saldos, simplificar, ajustar_pagos
from dominio.gasto import Gasto


def gasto_de(g):
    return {
        "pagador_id": g.pagador_id,
        "monto": g.monto,
        "partes": [{"usuario_id": u, "monto": m} for u, m in g.reparto.items()],
    }


def test_un_gasto_en_partes_iguales_le_deben_al_que_pago():
    saldos = calcular_saldos([gasto_de(Gasto(1, 8, 8, "Pizza", "3000", [8, 9, 55]))])

    assert saldos == {8: Decimal("2000.00"), 9: Decimal("-1000.00"), 55: Decimal("-1000.00")}
    assert simplificar(saldos) == [(9, 8, Decimal("1000.00")), (55, 8, Decimal("1000.00"))]


def test_las_deudas_cruzadas_se_simplifican():
    gastos = [gasto_de(Gasto(1, 8, 8, "Cena", "2000", [8, 9])), gasto_de(Gasto(1, 9, 9, "Taxi", "1000", [8, 9]))]

    assert simplificar(calcular_saldos(gastos)) == [(9, 8, Decimal("500.00"))]


def test_deuda_en_cadena_se_resuelve_con_menos_pagos():
    # 9 le debe 100 a 8 y 55 le debe 100 a 9: alcanza con que 55 le pague 100 a 8
    gastos = [
        gasto_de(Gasto(1, 8, 8, "A", "200", [9, 8], partes={9: "100", 8: "100"})),
        gasto_de(Gasto(1, 9, 9, "B", "200", [55, 9], partes={55: "100", 9: "100"})),
    ]

    assert simplificar(calcular_saldos(gastos)) == [(55, 8, Decimal("100.00"))]


def test_un_pago_salda_la_deuda():
    gastos = [gasto_de(Gasto(1, 8, 8, "Pizza", "3000", [8, 9, 55]))]
    pagos = [{"deudor_id": 9, "acreedor_id": 8, "monto": Decimal("1000.00")}]

    assert simplificar(calcular_saldos(gastos, pagos)) == [(55, 8, Decimal("1000.00"))]


def test_todo_saldado_no_deja_deudas():
    gastos = [gasto_de(Gasto(1, 8, 8, "Pizza", "3000", [8, 9, 55]))]
    pagos = [
        {"deudor_id": 9, "acreedor_id": 8, "monto": Decimal("1000.00")},
        {"deudor_id": 55, "acreedor_id": 8, "monto": Decimal("1000.00")},
    ]

    assert simplificar(calcular_saldos(gastos, pagos)) == []


def test_sin_gastos_no_hay_deudas():
    assert simplificar(calcular_saldos([])) == []


def test_los_centavos_cierran_exactos():
    saldos = calcular_saldos([gasto_de(Gasto(1, 8, 8, "Bebidas", "1000", [8, 9, 55]))])

    assert sum(saldos.values()) == Decimal("0.00")
    assert sum(monto for _, _, monto in simplificar(saldos)) == Decimal("666.66")


def test_si_se_borra_el_gasto_el_pago_ya_no_vale():
    pagos = [{"deudor_id": 9, "acreedor_id": 8, "monto": Decimal("500.00")}]

    assert ajustar_pagos([], pagos) == [Decimal("0.00")]


def test_los_pagos_que_siguen_siendo_deuda_se_mantienen():
    gastos = [gasto_de(Gasto(1, 8, 8, "Pizza", "3000", [8, 9, 55]))]
    pagos = [{"deudor_id": 9, "acreedor_id": 8, "monto": Decimal("1000.00")}]

    assert ajustar_pagos(gastos, pagos) == [Decimal("1000.00")]


def test_un_pago_mas_grande_que_la_deuda_que_queda_se_achica():
    gastos = [gasto_de(Gasto(1, 8, 8, "Coca", "1000", [8, 9]))]
    pagos = [{"deudor_id": 9, "acreedor_id": 8, "monto": Decimal("1500.00")}]

    assert ajustar_pagos(gastos, pagos) == [Decimal("500.00")]


def test_despues_de_ajustar_no_quedan_deudas_al_reves():
    gastos = [gasto_de(Gasto(1, 8, 8, "Coca", "1000", [8, 9]))]
    pagos = [
        {"deudor_id": 9, "acreedor_id": 8, "monto": Decimal("500.00")},
        {"deudor_id": 9, "acreedor_id": 8, "monto": Decimal("500.00")},
    ]
    ajustados = [{**pago, "monto": monto} for pago, monto in zip(pagos, ajustar_pagos(gastos, pagos))]

    assert simplificar(calcular_saldos(gastos, ajustados)) == []
