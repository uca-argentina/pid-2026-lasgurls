import pytest
from datetime import datetime
from dominio.ubicacion import Ubicacion
from dominio.agenda.agenda import Agenda
from dominio.juntada.juntada import Juntada

AHORA = datetime(2026, 9, 1, 12, 0)


def test_ubicacion_valida():
    ubicacion = Ubicacion("  Cafe Martinez, Av. Corrientes 1234 ")

    assert ubicacion.texto == "Cafe Martinez, Av. Corrientes 1234"


def test_ubicacion_vacia_es_valida():
    assert Ubicacion("   ").texto == ""
    assert Ubicacion(None).texto == ""


def test_ubicacion_demasiado_larga_es_invalida():
    with pytest.raises(ValueError) as error:
        Ubicacion("x" * 121)
    assert str(error.value) == "El lugar puede tener hasta 120 caracteres"


def test_ubicacion_de_exactamente120_caracteres_es_valida():
    assert len(Ubicacion("x" * 120).texto) == 120


def test_enlace_al_mapa():
    ubicacion = Ubicacion("Cafe Martinez, Av. Corrientes 1234")

    assert (
        ubicacion.enlace_mapa()
        == "https://www.google.com/maps/search/?api=1&query=Cafe+Martinez%2C+Av.+Corrientes+1234"
    )


def test_sin_ubicacion_no_hay_enlace():
    assert Ubicacion("").enlace_mapa() is None


def test_agenda_guarda_la_ubicacion():
    agenda = Agenda(1, "15/09/2026", "Gimnasio", "18:00", "19:00", ahora=AHORA, ubicacion=" Smart Fit Palermo ")

    assert agenda.ubicacion == "Smart Fit Palermo"


def test_agenda_sin_ubicacion_queda_vacia():
    agenda = Agenda(1, "15/09/2026", "Gimnasio", "18:00", "19:00", ahora=AHORA)

    assert agenda.ubicacion == ""


def test_agenda_con_ubicacion_demasiado_larga_es_invalida():
    with pytest.raises(ValueError) as error:
        Agenda(1, "15/09/2026", "Gimnasio", "18:00", "19:00", ahora=AHORA, ubicacion="x" * 121)
    assert str(error.value) == "El lugar puede tener hasta 120 caracteres"


def test_juntada_guarda_la_ubicacion():
    juntada = Juntada(1, "15/09/2026", "Asado", "20:00", "23:00", [2], ahora=AHORA, ubicacion="Casa de Caro")

    assert juntada.ubicacion == "Casa de Caro"


def test_enlace_embebido():
    assert (
        Ubicacion("Cafe Martinez").enlace_embebido() == "https://maps.google.com/maps?q=Cafe+Martinez&z=15&output=embed"
    )


def test_ubicacion_vacia_no_tiene_enlace_embebido():
    assert Ubicacion("").enlace_embebido() is None
