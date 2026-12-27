"""O SKILL.md liga o 3D Builds ao fluxo sem afrouxar as paradas."""

import re

import pytest
from conftest import SKILL

TEXTO = (SKILL / "SKILL.md").read_text(encoding="utf-8")


def _secao(titulo):
    return re.search(rf"^## {titulo}.*?(?=^## |\Z)", TEXTO, re.DOTALL | re.MULTILINE).group(0)


@pytest.mark.parametrize("titulo, trecho", [
    ("Passo 0", "--builds-3d"),
    ("Passo 1", "referencias/3dbuilds.md"),
    ("Passo 2", "peça o\nOK outra vez"),
    ("Passo 3", "--cores"),
    ("Passo 4", "3dbuilds"),
])
def test_cada_passo_sabe_do_3d_builds(titulo, trecho):
    assert trecho in _secao(titulo)


def test_falha_do_modelador_nao_troca_em_silencio():
    assert "não troque de modelador em silêncio" in TEXTO.replace("\n  ", " ")
