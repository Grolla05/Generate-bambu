"""Partes de `helpers/fusion_kit.py` que rodam fora do Fusion.

As funções que usam `adsk` só rodam no Fusion; aqui ficam as puras e a garantia
de que o módulo importa sem o Fusion (os testes e o `reload` dependem disso).
"""

import ast
import math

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
    # os, shutil, tempfile e xml: SVG do usuário separado por cor (#74)
    assert raizes <= {"adsk", "math", "os", "re", "shutil", "tempfile", "xml"}, raizes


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


def test_raio_de_canto_tira_a_parede_por_dentro():
    """O shell herda o fillet de fora: o canto de dentro sai com raio - parede."""
    assert kit.checar_raio_canto(4.0, 1.68, 60.0) == pytest.approx(2.32)


def test_raio_de_canto_zero_desliga():
    assert kit.checar_raio_canto(0, 1.68) == 0


@pytest.mark.parametrize("raio", [1.0, 1.68])
def test_raio_ate_a_parede_deixa_o_canto_de_dentro_vivo(raio):
    with pytest.raises(ValueError, match="maior que a parede"):
        kit.checar_raio_canto(raio, 1.68)


@pytest.mark.parametrize("raio,lado", [(-1.0, None), (30.0, 60.0)])
def test_raio_de_canto_fora_da_faixa(raio, lado):
    with pytest.raises(ValueError):
        kit.checar_raio_canto(raio, 1.68, lado)


def test_raio_do_fundo_cabe_no_canto_de_dentro():
    assert kit.checar_raio_fundo(1.5, 2.32) == 1.5
    assert kit.checar_raio_fundo(1.5) == 1.5          # canto vivo: fundo sozinho
    assert kit.checar_raio_fundo(0, 0.5) == 0


@pytest.mark.parametrize("mm,dentro", [(2.32, 2.32), (2.5, 2.32)])
def test_raio_do_fundo_maior_que_o_canto_para(mm, dentro):
    """O fillet do fundo corre ao longo do arco de dentro: só cabe menor que ele."""
    with pytest.raises(ValueError, match="não cabe no canto de dentro"):
        kit.checar_raio_fundo(mm, dentro)


@pytest.mark.parametrize("mm", [-0.5, kit.RAIO_FUNDO_MAX + 0.1])
def test_raio_do_fundo_fora_da_faixa(mm):
    with pytest.raises(ValueError):
        kit.checar_raio_fundo(mm)


@pytest.mark.parametrize(("camadas", "mm"), [(3, 0.36), (4, 0.48), (5, 0.6)])
def test_embutido_de_3_a_5_camadas(camadas, mm):
    assert kit.profundidade_embutido(camadas) == pytest.approx(mm)


def test_embutido_padrao_na_faixa_da_issue():
    assert kit.EMBUTIDO_MIN <= kit.EMBUTIDO_CAMADAS <= kit.EMBUTIDO_MAX
    assert (kit.EMBUTIDO_MIN, kit.EMBUTIDO_MAX) == (3, 5)


@pytest.mark.parametrize("camadas", [2, 6, 0, -4])
def test_embutido_fora_de_3_a_5_camadas(camadas):
    with pytest.raises(ValueError, match="fora de 3 a 5"):
        kit.profundidade_embutido(camadas)


@pytest.mark.parametrize("camadas", [4.0, 3.5, "4", True])
def test_embutido_so_em_camadas_inteiras(camadas):
    with pytest.raises(ValueError, match="inteiro"):
        kit.profundidade_embutido(camadas)


def test_embutido_deixa_piso_na_base():
    assert kit.profundidade_embutido(5, espessura_mm=1.2) == pytest.approx(0.6)
    with pytest.raises(ValueError, match="piso"):
        kit.profundidade_embutido(5, espessura_mm=1.08)


def test_estilo_cor_escolhe_embutido_ou_relevo():
    assert kit.estilo_embutido("embutido") is True
    assert kit.estilo_embutido("relevo") is False


@pytest.mark.parametrize("ruim", ["gravado", "embutida", "", None])
def test_estilo_cor_desconhecido(ruim):
    with pytest.raises(ValueError, match="relevo, embutido"):
        kit.estilo_embutido(ruim)


@pytest.mark.parametrize("estilo", ["relevo", "embutido"])
def test_face_na_mesa_sempre_embutido(estilo):
    assert kit.estilo_da_face(estilo, True) == "embutido"
    assert kit.estilo_da_face(estilo, False) == estilo


def test_face_na_mesa_recusa_estilo_desconhecido():
    with pytest.raises(ValueError, match="relevo, embutido"):
        kit.estilo_da_face("gravado", True)


def test_face_na_mesa_avisa_traco_abaixo_de_1_mm():
    # Arial Black a 6 mm: ~0,9 mm de traço, passa do aviso geral (0,8) e não do da mesa
    assert kit.aviso_traco("Arial Black", 6.0) is None
    aviso = kit.aviso_face_na_mesa(True, "Arial Black", 6.0)
    assert "descola" in aviso and "~0.90 mm" in aviso
    assert kit.aviso_face_na_mesa(True, "Arial Black", 7.0) is None


def test_face_na_mesa_aviso_usa_o_menor_texto_e_ignora_desligado():
    assert kit.aviso_face_na_mesa(True, "Arial Black", 12.0, None) is None
    assert "a 6.0 mm" in kit.aviso_face_na_mesa(True, "Arial Black", 12.0, 6.0)
    assert kit.aviso_face_na_mesa(True, "Arial Black", None) is None


def test_sem_face_na_mesa_nao_avisa():
    assert kit.aviso_face_na_mesa(False, "Arial", 3.0) is None


def test_arial_de_6_mm_avisa_traco_fino():
    assert kit.traco_estimado("Arial", 6.0) == pytest.approx(0.54)
    assert "pode sumir" in kit.aviso_traco("Arial", 6.0)


def test_arial_black_de_6_mm_passa():
    assert kit.traco_estimado("Arial Black", 6.0) >= kit.PAREDE_AVISO_MM
    assert kit.aviso_traco("Arial Black", 6.0) is None


def test_traco_abaixo_de_uma_linha_nao_sai():
    assert "não sai" in kit.aviso_traco("Arial", 4.0)


def test_fonte_fora_da_tabela_estima_por_baixo():
    assert kit.traco_estimado("Papyrus", 10.0) == pytest.approx(
        10.0 * min(kit.TRACO_FONTE.values()))
    assert "fora da tabela" in kit.aviso_traco("Papyrus", 6.0)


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


def test_x_tangente_encosta_no_ponto_mais_proximo():
    # ponto na mesma altura: centro a um raio à esquerda
    assert kit.x_tangente([(10.0, 0.0), (20.0, 0.0)], 0.0, 3.0) == pytest.approx(7.0)
    # ponto 3 mm acima com raio 5: encosta a 4 mm na horizontal
    assert kit.x_tangente([(10.0, 3.0)], 0.0, 5.0) == pytest.approx(6.0)
    # ponto mais à esquerda, mas longe na vertical, não conta
    assert kit.x_tangente([(2.0, 9.0), (10.0, 0.0)], 0.0, 3.0) == pytest.approx(7.0)


def test_x_tangente_sem_ponto_na_faixa():
    with pytest.raises(ValueError):
        kit.x_tangente([(0.0, 10.0)], 0.0, 3.0)


# --- encaixes prontos (F9) ---------------------------------------------------

def _em_camadas(mm):
    return abs(mm / kit.CAMADA - round(mm / kit.CAMADA)) < 1e-6


@pytest.mark.parametrize(("mm", "n"), [(3.0, 25), (2.0, 17), (0.12, 1), (0.13, 2), (0, 0)])
def test_camadas_acima_arredonda_para_cima(mm, n):
    assert kit.camadas_acima(mm) == n


def test_primeira_camada_do_kit_igual_a_do_perfil():
    # scripts/perfis.py grava initial_layer_print_height = 2 * camada
    assert kit.PRIMEIRA_CAMADA == pytest.approx(2 * kit.CAMADA)


@pytest.mark.parametrize(("z", "k"), [(0.24, 2), (0.36, 3), (3.72, 31)])
def test_camada_da_pausa_conta_a_primeira_camada_dupla(z, k):
    assert kit.camada_da_pausa(z) == k


@pytest.mark.parametrize("z", [0.12, 0.30])
def test_camada_da_pausa_recusa_z_fora_do_comeco_de_camada(z):
    with pytest.raises(ValueError):
        kit.camada_da_pausa(z)


@pytest.mark.parametrize("ima", sorted(kit.IMAS))
@pytest.mark.parametrize("modo", ["topo", "fundo", "embutido"])
def test_bolsao_de_ima_cobre_o_ima_com_folga_e_em_camadas(ima, modo):
    diam, alt = kit.IMAS[ima]
    m = kit.medidas_ima(ima, 6.0, modo)
    assert m["diametro_mm"] == pytest.approx(diam + 2 * kit.FOLGA_INSERTO)
    assert 0.1 <= (m["diametro_mm"] - diam) / 2 <= 0.2
    assert m["profundidade_mm"] > alt
    assert all(_em_camadas(z) for z in m["z_mm"])
    assert m["z_mm"][1] - m["z_mm"][0] == pytest.approx(m["profundidade_mm"])
    assert 0 <= m["z_mm"][0] and m["z_mm"][1] <= 6.0 + 1e-9


def test_bolsao_aberto_encosta_na_face_e_nao_pausa():
    topo = kit.medidas_ima("6x3", 4.8, "topo")
    fundo = kit.medidas_ima("6x3", 4.8, "fundo")
    assert topo["z_mm"][1] == pytest.approx(4.8) and topo["pausa_camada"] is None
    assert fundo["z_mm"][0] == 0 and fundo["pausa_camada"] is None


def test_ima_embutido_devolve_a_camada_exata_da_pausa():
    m = kit.medidas_ima("6x3", 4.8, "embutido")
    assert m["z_mm"] == (0.6, 3.72)
    assert m["pausa_camada"] == 31
    assert "camada 31" in m["mensagem"] and "3.84" in m["mensagem"]


def test_pausa_segue_a_peca_que_nao_comeca_na_mesa():
    m = kit.medidas_ima("8x2", 3.6, "embutido", base_mm=1.2)
    assert m["z_mm"][0] == pytest.approx(1.8)
    assert m["pausa_camada"] == kit.camada_da_pausa(m["z_mm"][1])


@pytest.mark.parametrize(("args", "erro"), [
    (("5x2", 4.8, "topo"), "fora da tabela"),
    (("6x3", 4.8, "lado"), "modo"),
    (("6x3", 3.6, "topo"), "piso"),
    (("6x3", 3.6, "embutido"), "teto"),
    (("6x3", 4.85, "topo"), "múltiplo"),
])
def test_bolsao_de_ima_recusa_o_que_nao_cabe(args, erro):
    with pytest.raises(ValueError, match=erro):
        kit.medidas_ima(*args)


@pytest.mark.parametrize("folga", [0.05, 0.3])
def test_folga_do_ima_fica_na_faixa_de_inserto(folga):
    with pytest.raises(ValueError):
        kit.medidas_ima("6x3", 4.8, "topo", folga=folga)


@pytest.mark.parametrize("rosca", sorted(kit.PORCAS))
def test_sextavado_da_porca_com_folga_e_passante(rosca):
    d, chave, alt = kit.PORCAS[rosca]
    m = kit.medidas_porca(rosca, 6.0)
    assert m["face"] == "fundo" and m["z_mm"][0] == 0
    assert m["medida_mm"] == pytest.approx(chave + 2 * kit.FOLGA_INSERTO)
    # raio do canto: entre faces = raio × √3
    assert m["raio_mm"] * 3 ** 0.5 == pytest.approx(m["medida_mm"], abs=1e-3)
    assert m["profundidade_mm"] > alt and _em_camadas(m["profundidade_mm"])
    assert d < m["passante_mm"] < m["medida_mm"]


@pytest.mark.parametrize("rosca", sorted(kit.INSERTOS_QUENTE))
def test_inserto_a_quente_sem_folga_e_com_fundo(rosca):
    furo, comprimento = kit.INSERTOS_QUENTE[rosca]
    m = kit.medidas_porca(rosca, 12.0, "quente")
    assert m["face"] == "topo" and m["z_mm"][1] == pytest.approx(12.0)
    assert m["medida_mm"] == furo
    assert m["profundidade_mm"] >= comprimento + kit.SOBRA_INSERTO_MM
    assert m["passante_mm"] is None


def test_porca_recusa_peca_fina_e_rosca_fora_da_tabela():
    with pytest.raises(ValueError, match="teto"):
        kit.medidas_porca("M3", 3.0)
    with pytest.raises(ValueError, match="tabela"):
        kit.medidas_porca("M5", 6.0)
    with pytest.raises(ValueError, match="tipo"):
        kit.medidas_porca("M3", 6.0, "rebite")


def test_furo_passante_soma_folga_justa_e_folga_do_furo():
    assert kit.furo_passante(3.0) == pytest.approx(3.6)
    assert kit.furo_passante(4.0) == pytest.approx(4.6)


def test_escareado_de_90_graus_para_parafuso_de_4():
    m = kit.medidas_escareado(4.0, 4.8)
    assert m == {"furo_mm": 4.6, "cabeca_mm": 8.4, "escareado_mm": 1.9}
    assert 4.8 - m["escareado_mm"] >= kit.PELE_MIN_CAMADAS * kit.CAMADA


def test_escareado_recusa_peca_fina_e_cabeca_menor_que_o_furo():
    with pytest.raises(ValueError, match="come a peça"):
        kit.medidas_escareado(4.0, 2.4)
    with pytest.raises(ValueError, match="não passa"):
        kit.medidas_escareado(4.0, 4.8, cabeca_mm=4.0)


def test_pendurador_aba_segura_a_cabeca_e_canal_cabe_a_cabeca():
    m = kit.medidas_pendurador(4.0, 8.0, 2.8, 6.0)
    assert m["fenda_mm"] == pytest.approx(4.8) and m["entrada_mm"] == pytest.approx(8.8)
    assert m["fenda_mm"] < 8.0 < m["entrada_mm"]       # haste corre, cabeça não sai
    assert m["z_mm"][2] - m["z_mm"][1] > 2.8
    assert all(_em_camadas(z) for z in m["z_mm"])
    assert 6.0 - m["z_mm"][2] >= kit.PELE_MIN_CAMADAS * kit.CAMADA - 1e-9


def test_pendurador_recusa_placa_fina():
    with pytest.raises(ValueError, match="teto"):
        kit.medidas_pendurador(espessura_mm=4.8)


def test_pino_em_d_e_furo_com_folga_por_lado():
    m = kit.medidas_pino(6.0)
    assert m["altura_mm"] == pytest.approx(9.0)            # 1,5 × diâmetro
    assert m["furo_diametro_mm"] - m["diametro_mm"] == pytest.approx(2 * kit.FOLGA_JUSTA)
    assert m["furo_chato_mm"] - m["chato_mm"] == pytest.approx(kit.FOLGA_JUSTA)
    assert m["chato_mm"] < m["diametro_mm"] / 2            # a face plana existe
    assert m["furo_mm"] > m["altura_mm"] and _em_camadas(m["furo_mm"])


def test_pino_recusa_fino_e_furo_que_nao_cabe():
    with pytest.raises(ValueError, match="quebra"):
        kit.medidas_pino(2.0)
    with pytest.raises(ValueError, match="teto"):
        kit.medidas_pino(6.0, espessura_mm=9.6)


def test_encaixes_no_fusion_cortam_so_o_corpo_dado():
    assert "participantBodies" in FONTE
    for nome in ("bolsao_ima", "inserto_porca", "furo_escareado", "pendurador",
                 "pino_alinhamento"):
        assert callable(getattr(kit, nome))


def test_texto_sem_quebra_e_uma_linha():
    assert kit.linhas_texto("Maria Clara") == ["Maria Clara"]


def test_quebra_so_no_barra_n_e_limpa_as_pontas():
    assert kit.linhas_texto("Felipe & Ana \n 12.12.2026") == ["Felipe & Ana", "12.12.2026"]


@pytest.mark.parametrize("ruim", ["", "Ana\n", "\nAna", "Ana\n\nLéo", "Ana\n  "])
def test_linha_em_branco_e_recusada(ruim):
    with pytest.raises(ValueError):
        kit.linhas_texto(ruim)


def test_uma_linha_parte_da_regra_de_sempre():
    # sem \n o tamanho não muda: mesmo texto_mm do chaveiro e da placa de antes
    assert kit.altura_inicial(24, kit.PROP_TEXTO) == kit.PROP_TEXTO * 24
    assert kit.altura_inicial(24, kit.PROP_TEXTO, 1) == kit.PROP_TEXTO * 24


def test_duas_linhas_dividem_a_altura_livre():
    assert kit.altura_inicial(32, 0.6, 2) == pytest.approx(9.6)


def test_altura_inicial_recusa_zero_linhas():
    with pytest.raises(ValueError):
        kit.altura_inicial(32, 0.6, 0)


def test_arco_curto_fica_com_o_respiro_da_faixa():
    # faixa de 25 a 37 mm: letra a 60% de 12 mm; em cima o pé fica a 25 + (12 - 8) / 2
    alt, ang = kit.arco_que_cabe(20, 8, 7.2, 25, 37)
    assert alt == pytest.approx(7.2)
    assert ang == pytest.approx(math.degrees(20 / 27))


def test_arco_embaixo_mede_no_pe_de_fora():
    _, ang = kit.arco_que_cabe(20, 8, 7.2, 25, 37, "baixo")
    assert ang == pytest.approx(math.degrees(20 / 35))


def test_arco_comprido_encolhe_ate_o_angulo_maximo():
    alt, ang = kit.arco_que_cabe(150, 8, 7.2, 25, 37)
    assert ang == pytest.approx(kit.ARCO_MAX)
    assert alt == pytest.approx(7.2 * math.radians(kit.ARCO_MAX) * 27 / 150)


def test_arco_com_acento_alto_encolhe_pela_faixa():
    alt, _ = kit.arco_que_cabe(20, 15, 7.2, 25, 37)
    assert alt == pytest.approx(7.2 * 12 / 15)


@pytest.mark.parametrize(("r_dentro", "r_fora"), [(30, 30), (37, 25), (0, 10)])
def test_arco_recusa_faixa_sem_largura(r_dentro, r_fora):
    with pytest.raises(ValueError):
        kit.arco_que_cabe(20, 8, 7.2, r_dentro, r_fora)


def test_arco_recusa_lado_desconhecido():
    with pytest.raises(ValueError):
        kit.arco_que_cabe(20, 8, 7.2, 25, 37, "esquerda")


def test_arco_maximo_nao_deita_a_letra():
    assert 90 <= kit.ARCO_MAX <= 180


# --- texturas de superfície (F5) ---------------------------------------------

def test_instancias_dentro_do_limite():
    assert kit.checar_instancias(24) == 24
    assert kit.checar_instancias(kit.INSTANCIAS_MAX) == kit.INSTANCIAS_MAX


@pytest.mark.parametrize("ruim", [0, -3, 2.5, True, kit.INSTANCIAS_MAX + 1])
def test_instancias_fora_do_limite_sao_recusadas(ruim):
    with pytest.raises(ValueError):
        kit.checar_instancias(ruim)


def test_parede_que_sobra_aceita_o_limite_e_recusa_abaixo():
    assert kit.parede_que_sobra(1.6, 0.8) == pytest.approx(kit.PAREDE_AVISO_MM)
    with pytest.raises(ValueError, match="0.8 mm"):
        kit.parede_que_sobra(1.6, 0.81)
    with pytest.raises(ValueError):
        kit.parede_que_sobra(1.6, -0.1)


def test_canal_nao_deixa_parede_abaixo_de_0_8():
    m = kit.medidas_nervuras(24, 2.0, 0.8, 30.0, 1.6, "canal")
    assert m["parede_min_mm"] >= kit.PAREDE_AVISO_MM - 1e-9
    with pytest.raises(ValueError, match="parede"):
        kit.medidas_nervuras(24, 2.0, 1.0, 30.0, 1.6, "canal")


def test_nervura_em_relevo_nao_come_a_parede_e_cola_sem_atravessar():
    m = kit.medidas_nervuras(24, 2.0, 1.5, 30.0, 1.6, "relevo")
    assert m["parede_min_mm"] == 1.6
    assert 0 < m["sobreposicao_mm"] < 1.6


@pytest.mark.parametrize(("n", "largura"), [(24, 0.6), (120, 1.0), (60, 2.5)])
def test_nervura_fina_ou_encostada_e_recusada(n, largura):
    with pytest.raises(ValueError):
        kit.medidas_nervuras(n, largura, 0.8, 30.0, 1.6)


def _inclinacoes(pontos):
    """Ângulo da vertical de cada lado do polígono (r, z) que não é horizontal."""
    angulos = []
    for (ra, za), (rb, zb) in zip(pontos, pontos[1:] + pontos[:1], strict=True):
        if abs(zb - za) > 1e-9:
            angulos.append(math.degrees(math.atan2(abs(rb - ra), abs(zb - za))))
    return angulos


def test_nervura_em_relevo_sobe_da_parede_a_45_graus():
    pts = kit.perfil_nervura(30.0, 5.0, 40.0, 77.0, 0.8, "relevo", 0.5)
    (r_a, z_a), (r_b, z_b) = pts[1], pts[2]
    assert z_b > z_a and math.degrees(math.atan2(r_b - r_a, z_b - z_a)) <= 45 + 1e-6
    assert max(r for r, _ in pts) == pytest.approx(40.8)
    assert pts[0][0] == pytest.approx(29.5)      # entra 0,5 na parede


def test_canal_tem_teto_a_45_graus_e_fundo_na_profundidade():
    pts = kit.perfil_nervura(30.0, 5.0, 40.0, 77.0, 0.6, "canal")
    assert min(r for r, _ in pts[:1]) == pytest.approx(29.4)
    assert all(a <= 45 + 1e-6 for a in _inclinacoes(pts))


def test_perfil_nervura_recusa_trecho_curto_e_parede_deitada():
    with pytest.raises(ValueError):
        kit.perfil_nervura(30.0, 5.0, 30.5, 5.5, 0.8)
    with pytest.raises(ValueError):
        kit.perfil_nervura(30.0, 5.0, 50.0, 15.0, 0.8)


def test_facetado_so_soma_plastico_e_a_quina_nao_pede_suporte():
    f = kit.secoes_facetado(30.0, 4.0, 40.0, 77.6, 8, 1.6)
    c = math.cos(math.pi / 8)
    (z0, a0), (zj, aj), (zk, ak), (z1, a1) = f["secoes"]
    assert z0 == 4.0 and z1 == 77.6 and z0 < zj < zk < z1
    r = lambda z: 30.0 + 10.0 * (z - 4.0) / 73.6     # noqa: E731
    # face a RECUO_FACETA da parede no corpo: parede mínima é a parede menos o recuo
    assert aj == pytest.approx(r(zj) - kit.RECUO_FACETA)
    assert f["parede_min_mm"] == pytest.approx(1.6 - kit.RECUO_FACETA)
    # saia: quina cresce no máximo 1 mm por mm e começa dentro da parede
    assert (aj - a0) / c <= (zj - z0) + 1e-6
    assert a0 / c < r(z0) and a1 / c < r(z1)
    assert f["canto_graus"] < 45
    # núcleo no meio da parede: a capa não enche o lado de dentro
    for z, raio in f["nucleo"]:
        assert r(z) - 1.6 < raio < r(z) - kit.RECUO_FACETA


@pytest.mark.parametrize("lados", [4, 37, 8.0])
def test_facetado_recusa_lados_fora_da_faixa(lados):
    with pytest.raises(ValueError):
        kit.secoes_facetado(30.0, 4.0, 40.0, 77.6, lados, 1.6)


def test_facetado_recusa_parede_fina_e_trecho_curto():
    with pytest.raises(ValueError, match="parede"):
        kit.secoes_facetado(30.0, 4.0, 40.0, 77.6, 8, 0.85)
    with pytest.raises(ValueError, match="curto"):
        kit.secoes_facetado(30.0, 4.0, 30.5, 9.0, 6, 1.6)


def test_grade_hex_cabe_na_area_com_margem_e_barra():
    m = kit.medidas_grade_hex(47.4, 47.0, 6.0, 2.0, 2.0)
    largura = 2 * 6.0 / math.sqrt(3)
    # A e B, todas as cópias, ficam dentro da área menos a margem
    ox, oy = m["origem_mm"]
    xs = [ox + i * m["passo_x_mm"] + d for i in range(m["nx"]) for d in (0, m["passo_x_mm"] / 2)]
    ys = [oy + j * m["passo_y_mm"] + d for j in range(m["ny"]) for d in (0, m["passo_y_mm"] / 2)]
    assert min(xs) - largura / 2 >= -47.4 / 2 + 2.0 - 1e-6
    assert max(xs) + largura / 2 <= 47.4 / 2 - 2.0 + 1e-6
    assert min(ys) - 3.0 >= -47.0 / 2 + 2.0 - 1e-6
    assert max(ys) + 3.0 <= 47.0 / 2 - 2.0 + 1e-6
    # vizinho de face a face (vertical e diagonal) a furo + barra: sobra a barra
    assert m["passo_y_mm"] - 6.0 == pytest.approx(2.0)
    diagonal = math.hypot(m["passo_x_mm"] / 2, m["passo_y_mm"] / 2)
    assert diagonal - 6.0 == pytest.approx(2.0, abs=1e-4)
    assert m["furos"] == 2 * m["instancias"] == 2 * m["nx"] * m["ny"]
    assert 0 < m["aberto_pct"] < 100


@pytest.mark.parametrize(("kw", "erro"), [
    (dict(barra_mm=0.6), "barra"), (dict(margem_mm=0.5), "margem"),
    (dict(furo_mm=1.0), "furo"), (dict(furo_mm=40.0), "pequena"),
    (dict(furo_mm=2.0, barra_mm=0.8, maximo=10), "limite"),
])
def test_grade_hex_recusa_fino_grande_e_demais(kw, erro):
    with pytest.raises(ValueError, match=erro):
        kit.medidas_grade_hex(47.4, 47.0, **kw)


def test_recartilhado_v_de_90_e_passo():
    m = kit.medidas_recartilhado(15.0, 48, 0.6, 90.0)
    assert m["abertura_mm"] == pytest.approx(1.2)
    assert m["passo_mm"] == pytest.approx(2 * math.pi * 15 / 48, abs=0.01)
    assert m["parede_min_mm"] is None


@pytest.mark.parametrize(("args", "erro"), [
    ((15.0, 48, 0.3, 90.0), "boca"),          # V estreito: o bico fecha
    ((15.0, 96, 0.6, 90.0), "passo"),         # cortes se comendo
    ((15.0, 48, 0.6, 150.0), "use de"),
    ((15.0, 200, 0.6, 90.0), "limite"),
])
def test_recartilhado_recusa_v_fino_cortes_demais(args, erro):
    with pytest.raises(ValueError, match=erro):
        kit.medidas_recartilhado(*args)


def test_recartilhado_em_tampa_oca_respeita_a_parede():
    assert kit.medidas_recartilhado(20.0, 40, 0.6, 90.0, 1.6)["parede_min_mm"] == 1.0
    with pytest.raises(ValueError, match="parede"):
        kit.medidas_recartilhado(20.0, 40, 0.6, 90.0, 1.2)


def test_texturas_usam_compute_option_e_limitam_instancias():
    for nome in ("nervuras", "grade_hex", "recartilhado"):
        arvore = ast.parse(FONTE)
        no = next(n for n in arvore.body if isinstance(n, ast.FunctionDef) and n.name == nome)
        codigo = ast.get_source_segment(FONTE, no)
        assert "checar_instancias" in codigo or "medidas_" in codigo, nome
    assert "patternComputeOption" in FONTE
    with pytest.raises(ValueError):
        kit._checar_compute("rapido")


# --- contraste e contorno do texto (#65) --------------------------------------

def test_luminancia_dos_extremos():
    assert kit.luminancia("#000000") == 0
    assert kit.luminancia("#FFFFFF") == pytest.approx(1)


def test_contraste_vai_de_1_a_21_e_e_simetrico():
    assert kit.contraste("#000000", "#ffffff") == pytest.approx(21)
    assert kit.contraste("#1f4e9c", "#1F4E9C") == pytest.approx(1)
    assert kit.contraste("#f4ee2a", "#ffffff") == pytest.approx(kit.contraste("#ffffff", "#f4ee2a"))


def test_amarelo_sobre_branco_avisa_e_sugere_o_preto():
    assert kit.contraste("#F4EE2A", "#FFFFFF") < 1.5
    aviso = kit.aviso_contraste("#F4EE2A", "#FFFFFF")
    assert aviso and "Black #000000" in aviso and "CONTORNO_MM" in aviso


def test_branco_sobre_azul_nao_avisa():
    assert kit.aviso_contraste("#ffffff", "#1f4e9c") is None


def test_amarelo_com_contorno_escuro_nao_avisa():
    assert kit.aviso_contraste("#F4EE2A", "#222222") is None


def test_limite_de_contraste_e_o_do_wcag_para_texto_grande():
    assert kit.CONTRASTE_MIN == 3.0
    # cinza #999999 sobre branco fica abaixo de 3:1, #888888 acima
    assert kit.aviso_contraste("#999999", "#ffffff")
    assert kit.aviso_contraste("#888888", "#ffffff") is None


def test_catalogo_do_kit_igual_ao_do_cores():
    import cores
    assert list(kit.CORES_CATALOGO) == [(c["nome"], c["cor"]) for c in cores.CATALOGO_PADRAO]


def test_maior_contraste_aceita_o_catalogo_do_usuario():
    meus = [{"nome": "Azul", "material": "PLA", "cor": "#0A2989"},
            {"nome": "Branco", "material": "PLA", "cor": "#FFFFFF"}]
    nome, cor, razao = kit.cor_de_mais_contraste("#F4EE2A", meus)
    assert (nome, cor) == ("Azul", "#0A2989") and razao > 3
    assert "Azul #0A2989" in kit.aviso_contraste("#FFFFFF", "#F7E6DE", meus)


def test_maior_contraste_recusa_catalogo_vazio():
    with pytest.raises(ValueError):
        kit.cor_de_mais_contraste("#ffffff", [])


@pytest.mark.parametrize("mm", [0, 0.0, 0.8, 1.0, 1.2])
def test_contorno_na_faixa_ou_desligado(mm):
    assert kit.checar_contorno(mm) == mm


@pytest.mark.parametrize("mm", [0.5, 1.5, -1.0])
def test_contorno_fora_da_faixa(mm):
    with pytest.raises(ValueError):
        kit.checar_contorno(mm)


def test_contorno_padrao_na_faixa_e_acima_do_que_some():
    assert kit.CONTORNO_MIN <= kit.CONTORNO_MM <= kit.CONTORNO_MAX
    assert kit.CONTORNO_MIN >= kit.PAREDE_AVISO_MM


# --- fontes curadas e espaçamento (#65) ---------------------------------------

def test_toda_fonte_curada_tem_traco_medido():
    for fonte in kit.FONTES_ESTILO.values():
        assert fonte in kit.TRACO_FONTE, fonte


@pytest.mark.parametrize("estilo", sorted(kit.FONTES_ESTILO))
def test_fonte_curada_passa_do_traco_minimo_a_8_mm(estilo):
    assert kit.aviso_traco(kit.FONTES_ESTILO[estilo], 8.0) is None


def test_fontes_da_issue_presentes():
    assert {"padrao", "arredondada", "condensada"} <= set(kit.FONTES_ESTILO)


def test_negrito_pelo_sufixo_bold():
    assert kit.fonte_e_estilo("Comic Sans MS Bold") == ("Comic Sans MS", True)
    assert kit.fonte_e_estilo("Arial Black") == ("Arial Black", False)


def test_negrito_engrossa_o_traco():
    assert kit.traco_estimado("Comic Sans MS Bold", 10) > kit.traco_estimado("Comic Sans MS", 10)


@pytest.mark.parametrize("fonte", ["Bahnschrift", "Bahnschrift SemiBold Condensed"])
def test_fonte_que_nao_extruda_e_recusada(fonte):
    with pytest.raises(ValueError, match="extrusão"):
        kit.fonte_e_estilo(fonte)


@pytest.mark.parametrize("pct", [0, 10, -10, 50])
def test_espacamento_na_faixa(pct):
    assert kit.checar_espacamento(pct) == pct


@pytest.mark.parametrize("pct", [-20, 80])
def test_espacamento_fora_da_faixa(pct):
    with pytest.raises(ValueError):
        kit.checar_espacamento(pct)



# --- vaso em spline e torção (F6) -------------------------------------------

RAIOS_ISSUE = [30.0, 38.0, 42.0, 34.0, 28.0]


def _spline_issue():
    return kit.spline_natural(RAIOS_ISSUE, kit.alturas_dos_raios(5, 4.0, 79.24))


def test_alturas_dos_raios_iguais_do_pe_a_boca():
    assert kit.alturas_dos_raios(5, 4.0, 84.0) == [4.0, 24.0, 44.0, 64.0, 84.0]
    with pytest.raises(ValueError, match="ao menos 3"):
        kit.alturas_dos_raios(2, 0.0, 10.0)
    with pytest.raises(ValueError, match="subir"):
        kit.alturas_dos_raios(4, 10.0, 10.0)


def test_spline_natural_passa_pelos_pontos_de_controle():
    zs = kit.alturas_dos_raios(5, 4.0, 79.24)
    pts = kit.spline_natural(RAIOS_ISSUE, zs, por_trecho=10)
    assert len(pts) == 4 * 10 + 1
    for r, z in zip(RAIOS_ISSUE, zs, strict=True):
        assert kit.raio_em(pts, z) == pytest.approx(r, abs=1e-9)
    assert [z for _, z in pts] == sorted(z for _, z in pts)


def test_spline_de_pontos_alinhados_e_a_reta():
    pts = kit.spline_natural([30.0, 32.0, 34.0, 36.0], [0.0, 10.0, 20.0, 30.0])
    for r, z in pts:
        assert r == pytest.approx(30.0 + z / 5)


@pytest.mark.parametrize(("raios", "alturas"), [
    ([30.0, -1.0, 30.0], [0.0, 10.0, 20.0]),
    ([30.0, 31.0, 32.0], [0.0, 10.0, 10.0]),
    ([30.0, 31.0], [0.0, 10.0]),
])
def test_spline_recusa_entrada_ruim(raios, alturas):
    with pytest.raises(ValueError):
        kit.spline_natural(raios, alturas)


def test_spline_da_issue_fica_abaixo_de_45_graus_em_toda_a_curva():
    ang = kit.checar_balanco_curva(_spline_issue())
    assert 20 < ang < 45


def test_balanco_e_conferido_ponto_a_ponto_nao_so_da_base_ao_topo():
    """Base e topo iguais (0° entre eles), barriga que abre demais no meio: recusa."""
    pts = kit.spline_natural([30.0, 50.0, 30.0], [0.0, 15.0, 30.0])
    assert math.degrees(math.atan2(abs(pts[-1][0] - pts[0][0]), 30.0)) == 0
    with pytest.raises(ValueError, match="pede suporte") as erro:
        kit.checar_balanco_curva(pts, "perfil em spline")
    assert "perto de z" in str(erro.value)


def test_curva_que_dobra_para_baixo_passa_de_90_graus():
    ang, z = kit.balanco_da_curva([(30.0, 0.0), (31.0, 5.0), (32.0, 4.0)])
    assert ang > 90 and z == pytest.approx(4.5)


def test_raio_em_interpola_e_prolonga_as_pontas():
    pts = [(30.0, 0.0), (32.0, 10.0), (32.0, 20.0)]
    assert kit.raio_em(pts, 5.0) == pytest.approx(31.0)
    assert kit.raio_em(pts, 15.0) == pytest.approx(32.0)
    assert kit.raio_em(pts, -5.0) == pytest.approx(29.0)
    assert kit.raio_em(pts, 25.0) == pytest.approx(32.0)


def test_torcidas_sem_giro_em_parede_reta_e_o_facetado_do_f5():
    reto = [(30.0, 4.0), (40.0, 77.64)]
    f6 = kit.secoes_torcidas(reto, 8, 1.6, 0.0)
    f5 = kit.secoes_facetado(30.0, 4.0, 40.0, 77.64, 8, 1.6)
    secoes6 = [v for z, a, _ in f6["secoes"] for v in (z, a)]
    assert secoes6 == pytest.approx([v for par in f5["secoes"] for v in par])
    nucleo6 = [v for par in f6["nucleo"] for v in par]
    assert nucleo6 == pytest.approx([v for par in f5["nucleo"] for v in par])
    assert f6["parede_min_mm"] == f5["parede_min_mm"]


def test_torcao_gira_por_igual_e_saia_e_telhado_nao_giram():
    f = kit.secoes_torcidas([(30.0, 4.0), (40.0, 77.64)], 6, 1.6, 30.0)
    giros = [g for _, _, g in f["secoes"]]
    assert giros[0] == 0 and giros[1] == 0          # saia
    assert giros[-1] == giros[-2] == 30.0           # telhado
    passos = [b - a for a, b in zip(giros[1:-1], giros[2:-1], strict=False)]
    assert max(passos) <= kit.PASSO_TORCAO + 1e-9
    assert max(passos) - min(passos) < 1e-3
    assert f["passo_graus"] == pytest.approx(3.0)


def test_torcao_aumenta_o_balanco_e_demais_e_recusada():
    reto = [(30.0, 4.0), (40.0, 77.64)]
    sem = kit.secoes_torcidas(reto, 6, 1.6, 0.0)["balanco_graus"]
    com = kit.secoes_torcidas(reto, 6, 1.6, 60.0)["balanco_graus"]
    assert com > sem
    with pytest.raises(ValueError, match="torcido"):
        kit.secoes_torcidas(reto, 6, 1.6, 200.0)


def test_torcidas_seguem_a_spline_com_nucleo_no_meio_da_parede():
    pts = [p for p in _spline_issue() if p[1] <= 77.64]
    f = kit.secoes_torcidas(pts, 8, 1.6, 45.0)
    assert f["n_secoes"] <= kit.SECOES_MAX
    assert len(f["nucleo"]) <= kit.NUCLEO_MAX
    for z, a, _ in f["secoes"][1:-1]:               # face tangente à parede, menos o recuo
        assert a == pytest.approx(kit.raio_em(pts, z) - kit.RECUO_FACETA, abs=1e-3)
    for z, r in f["nucleo"][1:-1]:
        assert r == pytest.approx(kit.raio_em(pts, z) - 0.8, abs=1e-3)
    assert f["balanco_graus"] <= 45


def test_torcidas_limita_as_secoes():
    f = kit.secoes_torcidas([(30.0, 4.0), (40.0, 77.64)], 12, 1.6, 120.0)
    assert f["n_secoes"] == kit.SECOES_MAX


# --- desenho do usuário (F7, #74) -----------------------------------------------------

FIXTURES = SKILL.parent.parent / "tests" / "fixtures"
SVG_DUAS_CORES = (FIXTURES / "desenho_duas_cores.svg").read_text(encoding="utf-8")


@pytest.mark.parametrize(("valor", "hexcor"), [
    ("#ABC", "#aabbcc"), ("#0A2989", "#0a2989"), ("rgb(10, 20, 30)", "#0a141e"),
    ("rgb(100%, 0%, 0%)", "#ff0000"), ("White", "#ffffff"), ("none", "none"),
    ("url(#degrade)", None), ("currentColor", None), (None, None),
])
def test_normalizar_cor(valor, hexcor):
    assert kit.normalizar_cor(valor) == hexcor


def test_grupos_da_fixture_por_cor_na_ordem_do_arquivo():
    info = kit.grupos_svg(SVG_DUAS_CORES)
    assert info["por"] == "cor" and info["avisos"] == []
    # o quadrado pega a cor do <style> (.fundo); a barra, do atributo; os dois juntos
    assert [(g["chave"], g["elementos"]) for g in info["grupos"]] == \
        [("#0a2989", 2), ("#ffffff", 1)]


def test_grupos_herdam_fill_do_g_e_preto_sem_fill():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg"><g fill="red"><rect width="1" '
           'height="1"/><circle r="1" style="fill:#00f"/></g><path d="M0 0 L1 0 L1 1 Z"/>'
           '</svg>')
    assert [g["chave"] for g in kit.grupos_svg(svg)["grupos"]] == \
        ["#ff0000", "#0000ff", "#000000"]


def test_grupos_por_camada_do_inkscape():
    ink = "http://www.inkscape.org/namespaces/inkscape"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="{ink}">'
           '<g inkscape:groupmode="layer" inkscape:label="Fundo"><rect fill="#111" '
           'width="1" height="1"/><rect fill="#111" width="2" height="1"/></g>'
           '<g inkscape:groupmode="layer" inkscape:label="Letras"><path fill="#eee" '
           'd="M0 0 L1 0 L1 1 Z"/></g></svg>')
    info = kit.grupos_svg(svg)
    assert info["por"] == "camada"
    assert [(g["chave"], g["cor"]) for g in info["grupos"]] == \
        [("Fundo", "#111111"), ("Letras", "#eeeeee")]


def test_grupos_avisam_traco_texto_e_imagem():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0 L1 1" fill="none" '
           'stroke="#000"/><text>Oi</text><image href="x.png"/>'
           '<defs><rect id="r" width="1" height="1"/></defs></svg>')
    info = kit.grupos_svg(svg)
    assert [g["chave"] for g in info["grupos"]] == [kit.SEM_COR]   # o rect do defs não conta
    juntos = " ".join(info["avisos"])
    assert "texto" in juntos and "bitmap" in juntos and "traço" in juntos


def test_grupos_recusam_svg_vazio_e_nao_svg():
    with pytest.raises(ValueError, match="sem forma"):
        kit.grupos_svg('<svg xmlns="http://www.w3.org/2000/svg"><text>x</text></svg>')
    with pytest.raises(ValueError, match="não é SVG"):
        kit.grupos_svg("<html/>")


def test_svg_do_grupo_mantem_viewbox_e_so_as_formas_do_grupo():
    branco = kit.svg_do_grupo(SVG_DUAS_CORES, "#ffffff")
    assert 'viewBox="0 0 40 30"' in branco
    assert "<circle" in branco and "<rect" not in branco and "<path" not in branco
    info = kit.grupos_svg(branco)
    assert [g["chave"] for g in info["grupos"]] == ["#ffffff"]
    azul = kit.grupos_svg(kit.svg_do_grupo(SVG_DUAS_CORES, "#0a2989"))
    assert [(g["chave"], g["elementos"]) for g in azul["grupos"]] == [("#0a2989", 2)]
    with pytest.raises(ValueError, match="não existe"):
        kit.svg_do_grupo(SVG_DUAS_CORES, "#123456")


def test_escala_desenho_mantem_a_proporcao():
    fator, altura = kit.escala_desenho(8.73, 6.88, 60.0)   # fixture importada, em mm
    assert fator == pytest.approx(60 / 8.73)
    assert altura == pytest.approx(6.88 * 60 / 8.73)
    with pytest.raises(ValueError, match="sem área"):
        kit.escala_desenho(0, 5, 60)
    with pytest.raises(ValueError, match="pelo menos"):
        kit.escala_desenho(10, 5, 2)


QUADRADO = [(0, 0), (10, 0), (10, 10), (0, 10)]
FURO = [(3, 3), (7, 3), (7, 7), (3, 7)]
ILHA = [(4, 4), (6, 4), (6, 6), (4, 6)]


def test_ponto_interno_cai_dentro_de_c_e_de_anel():
    c = [(0, 0), (10, 0), (10, 2), (2, 2), (2, 8), (10, 8), (10, 10), (0, 10)]
    p = kit.ponto_interno([c])
    assert kit.ponto_no_poligono(p, c)
    anel = kit.ponto_interno([QUADRADO, FURO])
    assert kit.ponto_no_poligono(anel, QUADRADO) and not kit.ponto_no_poligono(anel, FURO)


def test_perfis_cheios_par_impar():
    # anel (quadrado - furo), furo - ilha, ilha: cheio, vazio, cheio
    assert kit.perfis_cheios([[QUADRADO, FURO], [FURO, ILHA], [ILHA]]) == [True, False, True]
    # duas formas lado a lado, nenhuma cerca a outra
    lado = [(20, 0), (30, 0), (30, 10), (20, 10)]
    assert kit.perfis_cheios([[QUADRADO], [lado]]) == [True, True]


def test_encadear_vira_curva_do_avesso():
    # quatro lados de um quadrado, o primeiro e o terceiro ao contrário
    lados = [[(10, 0), (0, 0)], [(10, 0), (10, 10)], [(0, 10), (10, 10)], [(0, 10), (0, 0)]]
    poli = kit.encadear(lados)
    assert len(poli) == 4 and set(poli) == {(0, 0), (10, 0), (10, 10), (0, 10)}
    assert kit._area_poligono(poli) == pytest.approx(100)


def test_traco_da_tira_e_da_mancha_com_curva_dividida():
    # tira 1 x 20: 2 x 20 / 42 ~ 0,95
    tira = dict(area=20.0, curvas={"a": 20.0, "b": 1.0, "c": 20.0, "d": 1.0})
    assert kit.traco_dos_perfis([tira]) == [pytest.approx(40 / 42)]
    # dois quadrados 5 x 5 que dividem a curva "m": uma mancha 10 x 5, sem a curva do meio
    esq = dict(area=25.0, curvas={"m": 5.0, "e1": 5.0, "e2": 5.0, "e3": 5.0})
    dir_ = dict(area=25.0, curvas={"m": 5.0, "d1": 5.0, "d2": 5.0, "d3": 5.0})
    assert kit.traco_dos_perfis([esq, dir_]) == [pytest.approx(2 * 50 / 30)]


def test_aviso_traco_do_desenho_com_os_limites_do_validar():
    assert kit.aviso_traco_desenho(1.2, 60)["nivel"] is None
    assert kit.aviso_traco_desenho(None, 60)["nivel"] is None
    aviso = kit.aviso_traco_desenho(0.6, 60)
    assert aviso["nivel"] == "aviso" and aviso["largura_sugerida_mm"] == 80
    erro = kit.aviso_traco_desenho(0.3, 60)
    assert erro["nivel"] == "erro" and "LARGURA_MM" in erro["aviso"]
    assert kit.PAREDE_AVISO_MM == 0.8 and kit.PAREDE_ERRO_MM == 0.4


def test_slots_dos_grupos():
    grupos = [dict(chave="#0a2989", cor="#0a2989"), dict(chave="#ffffff", cor="#ffffff"),
              dict(chave=kit.SEM_COR, cor=None)]
    slots, avisos = kit.slots_dos_grupos(grupos, {"#0a2989": "#0A2989"}, "#FFFFFF",
                                         "#000000", 4)
    # sem cor vai com a cor padrão (branco), e divide o slot com o grupo branco
    assert slots == [dict(slot=2, cor="#0a2989"), dict(slot=3, cor="#ffffff"),
                     dict(slot=3, cor="#ffffff")]
    assert len(avisos) == 1 and "cores.py snap" in avisos[0]
    um, _ = kit.slots_dos_grupos(grupos, {}, "#FFFFFF", "#000000", 4, uma_cor=True)
    assert {s["slot"] for s in um} == {2}
    with pytest.raises(ValueError, match="slots"):
        kit.slots_dos_grupos(grupos, {kit.SEM_COR: "#FF6A13"}, "#FFFFFF", "#000000", 3)
