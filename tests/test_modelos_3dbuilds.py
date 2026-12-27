"""Peças-base em Partdown: o que dá para conferir sem o kernel do 3D Builds."""

import re

import cores
import pytest
from conftest import SKILL

BASE = SKILL / "modelos" / "3dbuilds"
MODELOS = sorted(p.name for p in BASE.iterdir() if p.is_dir())
CATALOGO = {f["cor"].upper() for f in cores.CATALOGO_PADRAO}


def _partes(modelo):
    return {p.stem: p.read_text(encoding="utf-8") for p in (BASE / modelo).glob("*.part")}


def test_os_tres_primeiros_estao_la():
    assert MODELOS == ["chaveiro", "placa_texto", "porta_copo"]


@pytest.mark.parametrize("modelo", MODELOS)
def test_montagem_usa_e_prende_todas_as_pecas(modelo):
    montagem = (BASE / modelo / "main.asm").read_text(encoding="utf-8")

    assert set(re.findall(r'part\("(\w+)\.part"\)', montagem)) == set(_partes(modelo))
    assert set(re.findall(r"fixed\(zero, (\w+)\.origem", montagem)) == set(_partes(modelo))


@pytest.mark.parametrize("modelo", MODELOS)
def test_contrato_das_pecas(modelo):
    partes = _partes(modelo)
    for nome, texto in partes.items():
        assert re.search(r'multicolor: true, piece: "\w+", layer: 0\.12 mm', texto), nome
        assert "frame origem = place(origin: [0, 0, 0], z: [0, 0, 1])" in texto, nome
        cor = re.search(r'color "(#[0-9a-f]{6})"', texto).group(1)
        assert cor.upper() in CATALOGO, nome
        # alturas em múltiplos da camada
        for altura in re.findall(r"(?:extrude\(\w+, |depth: )([^)\n]+)\)", texto):
            assert altura.endswith("* camada"), (nome, altura)
    pecas = {re.search(r'piece: "(\w+)"', t).group(1) for t in partes.values()}
    assert len(pecas) == 1
    assert len({re.search(r'color "(\S+)"', t).group(1) for t in partes.values()}) == 2


def test_porta_copo_tem_o_mesmo_texto_no_rebaixo_e_no_preenchimento():
    partes = _partes("porta_copo")
    textos = [re.search(r'text\("([^"]+)"', partes[n]).group(1) for n in ("base", "texto")]

    assert textos[0] == textos[1]
