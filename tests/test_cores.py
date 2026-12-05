"""ΔE2000 e mapeamento dos slots no AMS, sem impressora."""

import json
from datetime import datetime, timedelta, timezone

import cores
import pytest


@pytest.mark.parametrize(
    "lab1, lab2, esperado",
    [  # pares de Sharma, Wu e Dalal (2005), referência do CIEDE2000
        ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
        ((50, -1.3802, -84.2814), (50, 0, -82.7485), 1.0),
        ((50, 2.5, 0), (73, 25, -18), 27.1492),
        ((50, 0, 0), (50, -1, 2), 2.3669),
        ((2.0776, 0.0795, -1.135), (0.9033, -0.0636, -0.5514), 0.9082),
    ],
)
def test_delta_e_bate_com_a_referencia(lab1, lab2, esperado):
    assert cores.delta_e(lab1, lab2) == pytest.approx(esperado, abs=1e-4)


def test_mesma_cor_e_zero_e_branco_preto_e_longe():
    assert cores.distancia("#E8B647", "#e8b647ff") == pytest.approx(0, abs=1e-9)
    assert cores.distancia("#FFFFFF", "#000000") == pytest.approx(100, abs=0.1)


def _bandeja(slot, cor, material="PLA", vazia=False):
    return {"slot": slot, "cor": cor, "material": material, "em_uso": False, "vazia": vazia}


def test_mapeia_cada_slot_na_bandeja_mais_parecida():
    bandejas = [_bandeja(1, "#1A73E8"), _bandeja(2, "#000000"), _bandeja(3, "#E9B548")]
    slots = [{"slot": "slot1", "cor": "#E8B647"}, {"slot": "slot2", "cor": "#1B74E9"}]

    r = cores.mapear(slots, bandejas)

    assert r["mapa"] == {"slot1": 3, "slot2": 1}
    assert r["faltando"] == []
    assert r["delta_e"]["slot1"] < 2


def test_cor_que_nao_tem_no_ams_diz_onde_colocar():
    bandejas = [_bandeja(1, "#FFFFFF"), _bandeja(2, "#000000"), _bandeja(3, None, vazia=True)]
    slots = [{"slot": "slot1", "cor": "#FFFFFF"}, {"slot": "slot2", "cor": "#FF0000"}]

    r = cores.mapear(slots, bandejas)

    assert r["mapa"]["slot1"] == 1
    assert r["faltando"] == [{"slot": "slot2", "cor": "#FF0000", "material": None,
                              "colocar_na_bandeja": 2}]


def test_material_errado_nao_casa_mesmo_com_a_cor_igual():
    bandejas = [_bandeja(1, "#FF0000", "PETG"), _bandeja(2, "#EE1111", "PLA")]
    slots = [{"slot": "slot1", "cor": "#FF0000", "material": "PLA"}]

    assert cores.mapear(slots, bandejas)["mapa"] == {"slot1": 2}


def test_mais_slots_que_carreteis_usa_bandeja_livre():
    bandejas = [_bandeja(1, "#FFFFFF"), _bandeja(2, None, vazia=True)]
    slots = [{"slot": "slot1", "cor": "#FFFFFF"}, {"slot": "slot2", "cor": "#00FF00"}]

    r = cores.mapear(slots, bandejas)

    assert r["mapa"] == {"slot1": 1, "slot2": 2}
    assert r["faltando"][0]["colocar_na_bandeja"] == 2


def test_foto_do_ams_grava_e_le_com_idade(tmp_path):
    destino = tmp_path / "ams.json"

    def gravar(caminho, dados):
        caminho.write_text(json.dumps(dados), encoding="utf-8")

    cores.gravar_ams([_bandeja(1, "#FFFFFF")], destino, gravar)
    depois = datetime.now(timezone.utc) + timedelta(hours=2)
    bandejas, idade = cores.ler_ams(destino, agora=depois)

    assert bandejas[0]["cor"] == "#FFFFFF"
    assert idade == pytest.approx(7200, abs=5)


def test_catalogo_da_nome_ao_carretel(tmp_path):
    (tmp_path / "cores.json").write_text(json.dumps([
        {"nome": "Jade White", "material": "PLA", "cor": "#FFFFFF"},
        {"nome": "Sunflower Yellow", "material": "PLA", "cor": "#FEC600"},
        "lixo",
    ]), encoding="utf-8")

    catalogo = cores.ler_catalogo(tmp_path / "config.json")

    assert len(catalogo) == 2
    assert cores.nome_no_catalogo("#FDC500", "PLA", catalogo) == "Sunflower Yellow"
    assert cores.nome_no_catalogo("#0000FF", "PLA", catalogo) is None
    assert cores.ler_catalogo(tmp_path / "outro" / "config.json") == []
