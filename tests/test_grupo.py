import pytest
from dominio.grupo import Grupo


def test_grupo_valido():
    grupo = Grupo(1, "  Las de la facu ", [2, 3])

    assert grupo.creador_id == 1
    assert grupo.nombre == "Las de la facu"
    assert grupo.miembros_ids == [2, 3]


def test_grupo_sin_nombre_es_invalido():
    with pytest.raises(ValueError) as error:
        Grupo(1, "   ", [2, 3])
    assert str(error.value) == "El grupo tiene que tener un nombre"


def test_grupo_con_nombre_demasiado_largo_es_invalido():
    with pytest.raises(ValueError) as error:
        Grupo(1, "x" * 31, [2, 3])
    assert str(error.value) == "El nombre del grupo puede tener hasta 30 caracteres"


def test_grupo_de_exactamente30_caracteres_es_valido():
    grupo = Grupo(1, "x" * 30, [2])

    assert len(grupo.nombre) == 30


def test_grupo_sin_amigos_es_invalido():
    with pytest.raises(ValueError) as error:
        Grupo(1, "Las de la facu", [])
    assert str(error.value) == "El grupo tiene que tener al menos un amigo"


def test_grupo_con_miembros_en_none_es_invalido():
    with pytest.raises(ValueError) as error:
        Grupo(1, "Las de la facu", None)
    assert str(error.value) == "El grupo tiene que tener al menos un amigo"


def test_no_podes_estar_en_tu_propio_grupo():
    with pytest.raises(ValueError) as error:
        Grupo(1, "Las de la facu", [1, 2])
    assert str(error.value) == "No podes estar en tu propio grupo"
