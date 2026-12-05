"""Boas práticas no slicer: regras puras e o efeito no projeto fatiado."""

import boas_praticas as bp
import pytest


def _p(codigo, msg=""):
    return {"codigo": codigo, "nivel": "aviso", "slot": None, "corpo": None, "msg": msg}


def test_padrao_sem_problema_nao_mexe_em_nada():
    assert bp.ajustes([], "padrao") == ({}, [])


@pytest.mark.parametrize("problemas, intencao, esperado", [
    ([_p("base_pequena")], "padrao", {"brim_type", "brim_width"}),
    ([_p("pode_tombar")], "padrao",
     {"brim_type", "brim_width", "default_acceleration", "outer_wall_acceleration",
      "outer_wall_speed"}),
    ([_p("balanco", "precisa de suporte")], "padrao", {"enable_support", "support_type"}),
    ([_p("balanco", "sai, mais feio embaixo")], "padrao", set()),
    ([], "detalhe", {"outer_wall_speed", "default_acceleration", "outer_wall_acceleration"}),
    ([], "resistente", {"wall_loops", "sparse_infill_density"}),
    ([], "rapido", set()),
])
def test_tabela_de_regras(problemas, intencao, esperado):
    chaves, motivos = bp.ajustes(problemas, intencao)

    assert set(chaves) == esperado
    assert {c for m in motivos for c in m["chaves"]} == esperado


def test_esbelta_vence_o_detalhe_na_mesma_chave():
    chaves, _ = bp.ajustes([_p("pode_tombar")], "detalhe")

    assert chaves["default_acceleration"] == 2000  # o mais conservador


def test_intencao_invalida():
    with pytest.raises(ValueError, match="intenção"):
        bp.ajustes([], "turbo")


def test_candidatos_de_processo():
    assert bp.processos_candidatos("0.12mm Fine @BBL A1", "rapido") == [
        "0.24mm Draft @BBL A1", "0.24mm Standard @BBL A1", "0.12mm Fine @BBL A1"]
    assert bp.processos_candidatos("0.12mm Fine @BBL A1", "detalhe") == ["0.12mm Fine @BBL A1"]
    assert bp.processos_candidatos("Meu perfil", "rapido") == ["Meu perfil"]


def test_aplicar_respeita_o_formato_e_marca_a_diferenca():
    config = {"outer_wall_speed": ["200"], "wall_loops": "2",
              "different_settings_to_system": ["seam_position", ""]}

    aplicadas, ignoradas = bp.aplicar(
        config, {"outer_wall_speed": 60, "wall_loops": 4, "brim_type": "outer_only",
                 "inexistente": 1})

    assert config["outer_wall_speed"] == ["60"] and config["wall_loops"] == "4"
    assert config["brim_type"] == "outer_only"
    assert ignoradas == ["inexistente"]
    assert set(aplicadas) == {"outer_wall_speed", "wall_loops", "brim_type"}
    assert config["different_settings_to_system"][0] == \
        "brim_type;outer_wall_speed;seam_position;wall_loops"


def test_alturas_fora_da_camada():
    slots = [{"verts": [(0, 0, 0), (0, 0, 0.48), (0, 0, 0.84)]}]

    assert bp.alturas_fora_da_camada(slots, 0.12) == []
    assert bp.alturas_fora_da_camada(slots, 0.24) == [0.84]
