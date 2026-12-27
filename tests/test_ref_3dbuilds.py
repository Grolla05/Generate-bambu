"""A referência do 3D Builds: o exemplo dela usa o que o resto do fluxo aceita.

A Partdown só compila com o kernel do 3D Builds, que não entra no repositório: aqui se
confere o que dá para conferir sem ele.
"""

import re

import agrupar_3mf as ag
import cores
from conftest import SKILL

TEXTO = (SKILL / "referencias" / "3dbuilds.md").read_text(encoding="utf-8")
BLOCOS = re.findall(r"```partdown\n(.*?)```", TEXTO, re.DOTALL)


def _cores_do_exemplo():
    return [c.upper() for b in BLOCOS for c in re.findall(r'color "(#[0-9a-fA-F]{6})"', b)]


def test_exemplo_so_usa_cor_do_catalogo():
    catalogo = {f["cor"].upper() for f in cores.CATALOGO_PADRAO}

    assert _cores_do_exemplo()
    assert set(_cores_do_exemplo()) <= catalogo


def test_linha_de_cores_do_comando_bate_com_o_exemplo():
    linha = re.search(r'--cores "([^"]+)"', TEXTO).group(1)

    assert sorted(ag.cores_do_texto(linha).values()) == sorted(_cores_do_exemplo())


def test_exemplo_tem_chanfro_embaixo():
    assert "chamfer(edges(base.bottom, base.sides)" in BLOCOS[0]
