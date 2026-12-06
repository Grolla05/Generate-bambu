"""Partes de `helpers/fusion_kit.py` que rodam fora do Fusion.

As funções que usam `adsk` só rodam no Fusion; aqui ficam as puras e a garantia
de que o módulo importa sem o Fusion (os testes e o `reload` dependem disso).
"""

import ast

import fusion_kit as kit
import pytest
from conftest import SKILL

FONTE = (SKILL / "helpers" / "fusion_kit.py").read_text(encoding="utf-8")


def test_importa_fora_do_fusion():
    assert kit.adsk is None
    assert kit.CAMADA == 0.12


def test_cm_converte_milimetro():
    assert kit.cm(25) == 2.5
    assert kit.cm(0.12) == pytest.approx(0.012)


@pytest.mark.parametrize(("hexcor", "rgb"), [
    ("#1f4e9c", (31, 78, 156)),
    ("#FFFFFF", (255, 255, 255)),
    ("#000000", (0, 0, 0)),
])
def test_hex_para_rgb(hexcor, rgb):
    assert kit.hex_para_rgb(hexcor) == rgb


@pytest.mark.parametrize("ruim", ["1f4e9c", "#1f4e9", "#1f4e9cz", "#ggg000", None, 0x1F4E9C])
def test_hex_para_rgb_recusa_fora_do_padrao(ruim):
    with pytest.raises(ValueError):
        kit.hex_para_rgb(ruim)


def test_nome_da_cor_segue_o_contrato():
    import agrupar_3mf as ag

    nome = kit.nome_da_cor("#E8B647")
    assert nome == "cor_#e8b647"
    assert ag.RE_COR.match(nome)


def test_so_usa_stdlib_e_adsk():
    raizes = {
        apelido.name.split(".")[0]
        for no in ast.walk(ast.parse(FONTE))
        if isinstance(no, (ast.Import, ast.ImportFrom))
        for apelido in (no.names if isinstance(no, ast.Import) else [ast.alias(no.module or "")])
    }
    assert raizes <= {"adsk", "re"}, raizes


def test_nao_exporta_nem_salva():
    for proibido in ("exportManager", "saveAs", ".save(", "sendToPrintUtility"):
        assert proibido not in FONTE


def test_nome_curto_e_limitado_pela_altura():
    # "Ana" curto: largo 20, alto 15 numa área de 46 x 24 -> a altura aperta
    assert kit.fator_texto(20, 15, 46, 24) == pytest.approx(24 / 15)
    assert kit.fator_texto(30, 30, 46, 24) == pytest.approx(0.8)


def test_nome_comprido_e_limitado_pela_largura():
    assert kit.fator_texto(92, 10, 46, 24) == pytest.approx(0.5)


def test_acento_que_estoura_a_altura_encolhe_mesmo_cabendo_na_largura():
    # o bug do D1: só a largura era medida, e 40 < 46 passava
    assert kit.fator_texto(40, 26, 46, 24) < 1


@pytest.mark.parametrize(("larg", "alt"), [(0, 10), (10, 0), (-1, 5)])
def test_fator_texto_recusa_texto_sem_tamanho(larg, alt):
    with pytest.raises(ValueError):
        kit.fator_texto(larg, alt, 46, 24)


def test_folgas_texto_por_lado():
    area = (-19, -12, 27, 12)
    assert kit.folgas_texto((-15, -5, 23, 7), area) == (4, 7, 4, 5)
    assert min(kit.folgas_texto((-20, -5, 23, 7), area)) == -1


def test_proporcao_padrao_deixa_respiro():
    assert 0 < kit.PROP_TEXTO <= 0.6


def test_chanfro_padrao_na_faixa_do_fdm():
    assert 0.4 <= kit.CHANFRO_BASE <= 0.6
    assert kit.checar_chanfro(kit.CHANFRO_BASE, 3.0) == kit.CHANFRO_BASE


def test_chanfro_zero_desliga():
    assert kit.checar_chanfro(0, 0.5) == 0


@pytest.mark.parametrize("mm", [-0.1, 1.5])
def test_chanfro_fora_da_faixa(mm):
    with pytest.raises(ValueError):
        kit.checar_chanfro(mm)


def test_chanfro_nao_come_a_peca_fina():
    with pytest.raises(ValueError):
        kit.checar_chanfro(0.6, 1.0)


def test_arial_de_6_mm_avisa_traco_fino():
    assert kit.traco_estimado("Arial", 6.0) == pytest.approx(0.54)
    assert "pode sumir" in kit.aviso_traco("Arial", 6.0)


def test_arial_black_de_6_mm_passa():
    assert kit.traco_estimado("Arial Black", 6.0) >= kit.PAREDE_AVISO_MM
    assert kit.aviso_traco("Arial Black", 6.0) is None


def test_traco_abaixo_de_uma_linha_nao_sai():
    assert "não sai" in kit.aviso_traco("Arial", 4.0)


def test_fonte_fora_da_tabela_estima_por_baixo():
    assert kit.traco_estimado("Comic Sans MS", 10.0) == pytest.approx(
        10.0 * min(kit.TRACO_FONTE.values()))
    assert "fora da tabela" in kit.aviso_traco("Comic Sans MS", 6.0)


def test_limites_de_traco_iguais_aos_do_validar():
    import agrupar_3mf as ag

    assert kit.PAREDE_AVISO_MM == ag.PAREDE_AVISO_MM
    assert kit.PAREDE_ERRO_MM == ag.PAREDE_ERRO_MM
