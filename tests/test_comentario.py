import pytest
from dominio.comentario import Comentario


def test_comentario_valido():
    comentario = Comentario(1, 2, "  Llevo las empanadas ")

    assert comentario.juntada_id == 1
    assert comentario.usuario_id == 2
    assert comentario.texto == "Llevo las empanadas"


def test_comentario_vacio_es_invalido():
    with pytest.raises(ValueError) as error:
        Comentario(1, 2, "   ")
    assert str(error.value) == "El comentario no puede estar vacio"


def test_comentario_sin_texto_es_invalido():
    with pytest.raises(ValueError) as error:
        Comentario(1, 2, None)
    assert str(error.value) == "El comentario no puede estar vacio"


def test_comentario_demasiado_largo_es_invalido():
    with pytest.raises(ValueError) as error:
        Comentario(1, 2, "x" * 501)
    assert str(error.value) == "El comentario puede tener hasta 500 caracteres"


def test_comentario_de_exactamente500_caracteres_es_valido():
    comentario = Comentario(1, 2, "x" * 500)

    assert len(comentario.texto) == 500
