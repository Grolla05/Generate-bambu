"""Encaixe da tampa de `caixa_tampa.py` (#64): medidas puras, sem Fusion.

Carrega o modelo com um adsk falso (como `test_modelos_geometria.py`) e confere
`medidas_tampa()`: chanfro de entrada, lábio, trava snap ou ímã e dedeira.
"""
import sys
import types
from pathlib import Path

import fusion_kit
import pytest

adsk = types.ModuleType("adsk")
adsk.core = types.SimpleNamespace()
adsk.fusion = types.SimpleNamespace(FeatureOperations=types.SimpleNamespace(
    NewBodyFeatureOperation=0, JoinFeatureOperation=1, CutFeatureOperation=2))
ARQUIVO = (Path(__file__).resolve().parents[1] / "skills" / "generate-bambu" / "modelos"
           / "caixa_tampa.py")


@pytest.fixture
def ct(monkeypatch):
    for chave, valor in (("adsk", adsk), ("adsk.core", adsk.core), ("adsk.fusion", adsk.fusion)):
        monkeypatch.setitem(sys.modules, chave, valor)
    mod = types.ModuleType("caixa_tampa")
    exec(compile(ARQUIVO.read_text(encoding="utf-8"), "caixa_tampa", "exec"), mod.__dict__)
    return mod


def test_padrao_imprime_sem_trava_nem_dedeira(ct):
    m = ct.medidas_tampa(fusion_kit)
    assert (ct.TRAVA, ct.DEDEIRA) == ("nenhuma", False)
    assert 0.6 <= m["chanfro_aba"] <= 1.0
    assert m["labio"] == 0.5
    assert m["tampa_mm"] == [81.0, 61.0]
    assert "snap" not in m and "ima" not in m and "dedeira" not in m


def test_chanfro_zero_desliga(ct):
    ct.CHANFRO_ABA = 0
    assert ct.medidas_tampa(fusion_kit)["chanfro_aba"] == 0


@pytest.mark.parametrize("mm", [0.3, 1.2])
def test_chanfro_fora_da_faixa(ct, mm):
    ct.CHANFRO_ABA = mm
    with pytest.raises(ValueError, match="0,6 a 1 mm"):
        ct.medidas_tampa(fusion_kit)


def test_chanfro_nao_come_a_ponta_da_aba(ct):
    ct.ABA_PAREDE = 1.0
    with pytest.raises(ValueError, match="ponta"):
        ct.medidas_tampa(fusion_kit)


def test_trava_desconhecida(ct):
    ct.TRAVA = "rosca"
    with pytest.raises(ValueError, match="nenhuma, snap, ima"):
        ct.medidas_tampa(fusion_kit)


def test_snap_prende_e_rebaixo_folga(ct):
    ct.TRAVA = "snap"
    sn = ct.medidas_tampa(fusion_kit)["snap"]
    assert sn["prende_mm"] == pytest.approx(ct.RESSALTO - ct.FOLGA)
    assert sn["prende_mm"] >= 0.1
    # o rebaixo deixa a mesma folga radial da aba em volta do ressalto
    assert sn["folga_rebaixo_mm"] == pytest.approx(ct.FOLGA)
    s0, s1 = sn["ressalto_camadas"]
    g0, g1 = sn["rebaixo_camadas"]
    # montada, a camada s da aba cai na camada ALTURA - s da caixa: rebaixo envolve o ressalto
    assert g0 == ct.ALTURA_CAMADAS - s1 - ct.FOLGA_Z_CAMADAS
    assert g1 == ct.ALTURA_CAMADAS - s0 + ct.FOLGA_Z_CAMADAS
    # ressalto abaixo do chanfro da ponta
    assert s1 * ct.CAMADA <= ct.ABA_CAMADAS * ct.CAMADA - ct.CHANFRO_ABA
    assert sn["comprimento_mm"][0] > sn["comprimento_mm"][1] > 0


@pytest.mark.parametrize("ressalto", [0.2, 0.5])
def test_snap_ressalto_fora_da_faixa(ct, ressalto):
    ct.TRAVA, ct.RESSALTO = "snap", ressalto
    with pytest.raises(ValueError, match="0,3 a 0,4"):
        ct.medidas_tampa(fusion_kit)


def test_snap_nao_prende_com_folga_solta(ct):
    ct.TRAVA, ct.RESSALTO, ct.FOLGA = "snap", 0.35, 0.3
    with pytest.raises(ValueError, match="não prende"):
        ct.medidas_tampa(fusion_kit)


def test_snap_nao_invade_o_chanfro(ct):
    ct.TRAVA, ct.ABA_CAMADAS = "snap", 40
    with pytest.raises(ValueError, match="chanfro"):
        ct.medidas_tampa(fusion_kit)


def test_ima_pausas_e_posicao(ct):
    ct.TRAVA = "ima"
    mi = ct.medidas_tampa(fusion_kit)["ima"]
    r = fusion_kit.IMAS["6x3"][0] / 2 + fusion_kit.FOLGA_INSERTO
    # 0,8 mm de pele entre o bolsão e a face de fora da aba; 1,2 mm até a borda do pilar
    assert mi["centro_mm"] - r == pytest.approx(ct.FOLGA + 0.8)
    assert mi["lado_mm"] >= mi["centro_mm"] + r + 1.2
    assert len(mi["pausas"]) == 2 and mi["pausas"][0] < mi["pausas"][1]
    # pilar termina uma camada abaixo da ponta da aba montada
    assert (ct.PAREDE_CAMADAS + mi["pilar_camadas"]
            == ct.ALTURA_CAMADAS - ct.ABA_CAMADAS - ct.FOLGA_PONTA_CAMADAS)
    # o ímã da caixa fecha embaixo da tampa: pele de cima e de baixo + uma camada
    assert mi["distancia_mm"] == pytest.approx(
        2 * fusion_kit.PELE_MIN_CAMADAS * ct.CAMADA + ct.CAMADA)
    assert any("OPOSTO" in t for t in mi["mensagens"])


def test_ima_pausa_bate_com_o_kit(ct):
    ct.TRAVA = "ima"
    mi = ct.medidas_tampa(fusion_kit)["ima"]
    total = ct.TAMPA_CAMADAS + ct.ABA_CAMADAS
    tampa = fusion_kit.medidas_ima("6x3", total * ct.CAMADA, "embutido", mi["piso_tampa"])
    assert tampa["pausa_camada"] in mi["pausas"]


def test_ima_que_nao_cabe(ct):
    ct.TRAVA, ct.IMA = "ima", "12x3"
    with pytest.raises(ValueError, match="tabela"):
        ct.medidas_tampa(fusion_kit)


def test_dedeira_largura_do_arco(ct):
    ct.DEDEIRA = True
    d = ct.medidas_tampa(fusion_kit)["dedeira"]
    r, f = ct.DEDEIRA_RAIO, ct.DEDEIRA_FUNDO
    assert d["largura_mm"] == pytest.approx(2 * (r * r - (r - f) ** 2) ** 0.5, abs=0.05)


@pytest.mark.parametrize("trava", ["snap", "ima"])
def test_dedeira_com_trava(ct, trava):
    ct.DEDEIRA, ct.TRAVA = True, trava
    assert "dedeira" in ct.medidas_tampa(fusion_kit)


def test_dedeira_funda_encosta_no_rebaixo(ct):
    ct.DEDEIRA, ct.TRAVA, ct.DEDEIRA_FUNDO = True, "snap", 3.5
    with pytest.raises(ValueError, match="rebaixo"):
        ct.medidas_tampa(fusion_kit)


def test_ima_com_canto_arredondado_padrao(ct):
    ct.TRAVA = "ima"
    assert ct.RAIO_CANTO > 0
    assert "ima" in ct.medidas_tampa(fusion_kit)


def test_ima_recusa_canto_grande_demais(ct):
    ct.TRAVA, ct.RAIO_CANTO = "ima", 8.0
    with pytest.raises(ValueError, match="RAIO_CANTO"):
        ct.medidas_tampa(fusion_kit)
