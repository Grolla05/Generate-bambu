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


@pytest.mark.parametrize("modo", ["fillet", "chanfro"])
def test_acabamento_que_cabe_na_margem(modo):
    assert kit.checar_acabamento(modo, 0.8, margem_mm=3.0, espessura_mm=3.0) == 0.8


def test_acabamento_nenhum_ou_zero_desliga():
    assert kit.checar_acabamento("nenhum", 0.8, margem_mm=0.1) == 0
    assert kit.checar_acabamento("fillet", 0, margem_mm=0.1) == 0


def test_acabamento_padrao_na_faixa_da_issue():
    assert kit.ACABAMENTO_TOPO in kit.ACABAMENTOS
    assert 0.5 <= kit.ACABAMENTO_MM <= 1.0


@pytest.mark.parametrize("mm,margem", [(1.0, 1.0), (1.2, 1.0)])
def test_acabamento_que_nao_cabe_na_margem_para(mm, margem):
    """Raio >= margem até o relevo: o relevo ficaria pendurado sobre a curva."""
    with pytest.raises(ValueError, match="pendurado sobre a curva"):
        kit.checar_acabamento("fillet", mm, margem_mm=margem)


def test_acabamento_modo_desconhecido():
    with pytest.raises(ValueError, match="fillet, chanfro, nenhum"):
        kit.checar_acabamento("arredondado", 0.8)


@pytest.mark.parametrize("mm", [-0.1, kit.ACABAMENTO_MAX + 0.1])
def test_acabamento_fora_da_faixa(mm):
    with pytest.raises(ValueError):
        kit.checar_acabamento("chanfro", mm)


def test_acabamento_nao_come_a_parede_fina():
    with pytest.raises(ValueError, match="metade da espessura"):
        kit.checar_acabamento("fillet", 0.8, espessura_mm=1.56)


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


# --- câmera do 1d (zoom no detalhe e corte) ---------------------------------

def test_juntar_caixas_pega_os_extremos():
    assert kit.juntar_caixas([(0, 0, 0, 1, 1, 1), (-2, 0.5, 0, 0.5, 3, 0.2)]) == \
        (-2, 0, 0, 1, 3, 1)


def test_juntar_caixas_recusa_lista_vazia():
    with pytest.raises(ValueError):
        kit.juntar_caixas([])


def test_zoom_de_cima_centra_e_texto_fica_em_pe():
    # texto de 40 x 15 mm em cima de uma base: olha de +z, com +y para cima na imagem
    c = kit.camera_na_caixa((0, 0, 3, 40, 15, 3.84), "cima", margem=1.2, aspecto=1.6)
    assert c["alvo"] == pytest.approx((20, 7.5, 3.42))
    assert c["olho"][:2] == pytest.approx((20, 7.5))
    assert c["olho"][2] > 3.84
    assert c["cima"] == pytest.approx((0, 1, 0))
    # 40 / 1,6 = 25 > 15: a largura aperta; 20% de respiro
    assert c["largura"] == pytest.approx(48)
    assert c["altura"] == pytest.approx(30)


def test_zoom_alto_e_estreito_e_limitado_pela_altura():
    c = kit.camera_na_caixa((0, 0, 0, 10, 40, 1), "cima", margem=1.0, aspecto=1.6)
    assert c["altura"] == pytest.approx(40)
    assert c["largura"] == pytest.approx(64)


def test_vista_de_baixo_olha_de_menos_z():
    c = kit.camera_na_caixa((0, 0, 0, 60, 30, 3.84), "baixo")
    assert c["olho"][2] < 0
    assert c["olho"][:2] == pytest.approx((30, 15))


def test_vista_por_vetor_tem_z_para_cima():
    c = kit.camera_na_caixa((0, 0, 0, 80, 60, 40), (1, -0.6, 0.8))
    assert c["cima"][2] > 0
    assert sum(v * v for v in c["cima"]) == pytest.approx(1)


@pytest.mark.parametrize("vista", sorted(kit.VISTAS))
def test_toda_vista_enquadra_a_caixa_inteira(vista):
    caixa = (0, 0, 0, 80, 60, 40)
    c = kit.camera_na_caixa(caixa, vista, margem=1.0, aspecto=1.6)
    assert c["largura"] == pytest.approx(1.6 * c["altura"])
    assert c["altura"] <= (80 ** 2 + 60 ** 2 + 40 ** 2) ** 0.5   # nunca maior que a diagonal
    assert max(c["largura"], c["altura"]) >= 40                   # o menor lado sempre cabe


def test_margem_menor_que_1_corta_o_detalhe():
    with pytest.raises(ValueError):
        kit.camera_na_caixa((0, 0, 0, 1, 1, 1), "cima", margem=0.9)


def test_vista_sem_direcao_e_recusada():
    with pytest.raises(ValueError):
        kit.camera_na_caixa((0, 0, 0, 1, 1, 1), (0, 0, 0))
