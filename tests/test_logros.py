import pytest
from datetime import datetime
from dominio.gamificacion.logros import Logros, Estilo, resumen_del_mes


def test_sin_juntadas_no_hay_logros():
    logros = Logros([])

    assert logros.cumplidas == 0
    assert logros.racha_actual == 0
    assert logros.racha_maxima == 0
    assert logros.palabra is None
    assert logros.desbloqueados() == set()


def test_la_racha_cuenta_las_cumplidas_seguidas():
    logros = Logros([True, True, True])

    assert logros.racha_actual == 3
    assert logros.racha_maxima == 3
    assert logros.tiene_fuego


def test_faltar_corta_la_racha_pero_no_la_mejor():
    logros = Logros([True, True, True, True, False, True])

    assert logros.racha_actual == 1
    assert logros.racha_maxima == 4
    assert not logros.tiene_fuego


def test_palabra_cumplida():
    logros = Logros([True, True, True, False])

    assert logros.palabra == 75


def test_la_primera_juntada_desbloquea_el_color():
    assert Logros([True]).desbloqueados() == {"color"}


def test_lo_desbloqueado_no_se_pierde_aunque_se_corte_la_racha():
    logros = Logros([True, True, True, True, True, False])

    assert logros.racha_actual == 0
    assert logros.desbloqueados() == {"color", "forma", "marco"}


def test_racha_de10_desbloquea_todo():
    assert Logros([True] * 10).desbloqueados() == {"color", "forma", "marco", "titulo"}


def test_el_proximo_desbloqueo_cuenta_desde_la_racha_actual():
    proximo = Logros([True, True, True, False, True]).proximo()

    assert proximo["clave"] == "marco"
    assert proximo["faltan"] == 4


def test_sin_juntadas_el_proximo_es_el_color():
    proximo = Logros([]).proximo()

    assert proximo["clave"] == "color"
    assert proximo["faltan"] == 1


def test_con_todo_desbloqueado_no_hay_proximo():
    assert Logros([True] * 10).proximo() is None


def test_estilo_vacio_siempre_es_valido():
    estilo = Estilo("", "", "", "", False, set())

    assert estilo.color is None
    assert estilo.forma is None
    assert not estilo.degrade


def test_estilo_desbloqueado():
    estilo = Estilo("#5b7fa6", "estrella", "dorado", None, False, {"color", "forma", "marco"})

    assert estilo.color == "#5b7fa6"
    assert estilo.forma == "estrella"
    assert estilo.marco == "dorado"


def test_no_se_puede_usar_algo_bloqueado():
    with pytest.raises(ValueError) as error:
        Estilo(None, "estrella", None, None, False, {"color"})
    assert str(error.value) == "Todavía no desbloqueaste: forma del avatar"


def test_no_se_puede_usar_el_degrade_sin_desbloquearlo():
    with pytest.raises(ValueError) as error:
        Estilo(None, None, None, None, True, {"color", "forma", "marco"})
    assert str(error.value) == "Todavía no desbloqueaste el nombre con degradé"


def test_no_se_puede_usar_un_color_inventado():
    with pytest.raises(ValueError) as error:
        Estilo("red;background:url(x)", None, None, None, False, {"color"})
    assert str(error.value) == "Elegí un color de la lista"


def test_no_se_puede_usar_un_titulo_inventado():
    with pytest.raises(ValueError):
        Estilo(None, None, None, "Reina del universo", False, {"color", "forma", "marco", "titulo"})


def test_resumen_del_mes():
    juntadas = [
        {"inicio": datetime(2026, 11, 1, 20), "organizada": True, "companeros": [(2, "Sofi"), (3, "Caro")]},
        {"inicio": datetime(2026, 11, 8, 20), "organizada": False, "companeros": [(2, "Sofi")]},
        {"inicio": datetime(2026, 10, 30, 20), "organizada": False, "companeros": [(3, "Caro")]},
    ]

    resumen = resumen_del_mes(juntadas, 2026, 11)

    assert resumen["cantidad"] == 2
    assert resumen["organizadas"] == 1
    assert resumen["personas"] == 2
    assert resumen["mas_vista"] == {"nombre": "Sofi", "veces": 2}


def test_resumen_de_un_mes_sin_juntadas():
    resumen = resumen_del_mes([], 2026, 11)

    assert resumen["cantidad"] == 0
    assert resumen["mas_vista"] is None
