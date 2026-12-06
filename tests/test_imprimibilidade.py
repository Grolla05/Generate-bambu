"""Checagens de imprimibilidade do agrupar_3mf, com caixas montadas à mão."""

import time

import pytest
from agrupar_3mf import (
    bandas_de_cor,
    contato_mesa,
    imprimibilidade,
    montar_3mf,
    problemas_da_base,
)

# Cubo unitário com faces para fora.
_V = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
_T = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
      (3, 7, 6), (3, 6, 2), (0, 4, 7), (0, 7, 3), (1, 2, 6), (1, 6, 5)]


def _caixa(x0, y0, z0, dx, dy, dz):
    return [(x0 + x * dx, y0 + y * dy, z0 + z * dz) for x, y, z in _V], list(_T)


def _slot(nome, *caixas):
    malhas, verts, tris = [], [], []
    for i, (vs, ts) in enumerate(caixas):
        off = len(verts)
        verts += vs
        tris += [(a + off, b + off, c + off) for a, b, c in ts]
        malhas.append((f"{nome}_corpo{i + 1}", vs, ts))
    return {"slot": nome, "cor": "#FF0000FF", "verts": verts, "tris": tris,
            "corpos": [m[0] for m in malhas], "malhas": malhas}


def _codigos(problemas):
    return {(p["codigo"], p["nivel"]) for p in problemas}


def test_placa_boa_sem_nenhum_problema():
    base = _slot("slot1", _caixa(0, 0, 0, 60, 40, 3))
    letra = _slot("slot2", _caixa(10, 10, 3, 20, 10, 1.2))

    assert imprimibilidade([base, letra]) == []


def test_letra_fina_vira_aviso_ou_erro():
    base = _slot("slot1", _caixa(0, 0, 0, 60, 40, 3))
    aviso = _slot("slot2", _caixa(10, 10, 3, 0.6, 10, 1.2), _caixa(20, 10, 3, 10, 10, 1.2))
    erro = _slot("slot2", _caixa(10, 10, 3, 0.3, 10, 1.2), _caixa(20, 10, 3, 10, 10, 1.2))

    assert ("parede_fina", "aviso") in _codigos(imprimibilidade([base, aviso]))
    assert ("parede_fina", "erro") in _codigos(imprimibilidade([base, erro]))


def test_parede_de_1_2_mm_passa():
    base = _slot("slot1", _caixa(0, 0, 0, 60, 40, 3))
    letra = _slot("slot2", _caixa(10, 10, 3, 1.2, 10, 1.2), _caixa(20, 10, 3, 10, 10, 1.2))

    assert "parede_fina" not in {c for c, _ in _codigos(imprimibilidade([base, letra]))}


def test_letra_metade_fora_da_base_flutua():
    base = _slot("slot1", _caixa(0, 0, 0, 60, 40, 3))
    metade = _slot("slot2", _caixa(50, 10, 3, 20, 10, 1.2))
    quase_toda = _slot("slot2", _caixa(55, 10, 3, 20, 10, 1.2))

    assert ("flutuando", "aviso") in _codigos(imprimibilidade([base, metade]))
    assert ("flutuando", "erro") in _codigos(imprimibilidade([base, quase_toda]))


def test_corpo_no_ar_e_erro_e_balanco():
    base = _slot("slot1", _caixa(0, 0, 0, 60, 40, 3))
    no_ar = _slot("slot2", _caixa(10, 10, 10, 20, 10, 2))

    codigos = _codigos(imprimibilidade([base, no_ar]))
    assert ("flutuando", "erro") in codigos
    assert ("balanco", "aviso") in codigos


def test_teto_em_balanco_no_mesmo_corpo():
    # "T": pilar 10 × 10 com tampo 40 × 10 por cima, no mesmo slot mas corpos separados
    pilar = _caixa(15, 0, 0, 10, 20, 20)
    tampo = _caixa(0, 0, 20, 40, 20, 3)
    problemas = imprimibilidade([_slot("slot1", pilar, tampo)])

    balanco = [p for p in problemas if p["codigo"] == "balanco"]
    assert balanco and "suporte" in balanco[0]["msg"]
    assert balanco[0]["corpo"] == "slot1_corpo2"


def test_torre_alta_de_base_pequena():
    problemas = imprimibilidade([_slot("slot1", _caixa(0, 0, 0, 5, 5, 40))])

    assert {"base_pequena", "pode_tombar"} <= {p["codigo"] for p in problemas}


def test_peca_que_toca_a_mesa_num_ponto():
    # Octaedro em pé: só o vértice de baixo encosta (como a esfera do Blender).
    vs = [(0, 0, 0), (10, 0, 10), (0, 10, 10), (-10, 0, 10), (0, -10, 10), (0, 0, 20)]
    anel = [1, 2, 3, 4]
    ts = [(0, anel[(i + 1) % 4], anel[i]) for i in range(4)] \
        + [(5, anel[i], anel[(i + 1) % 4]) for i in range(4)]
    corpo = {"slot": "slot1", "cor": "#FF0000FF", "verts": vs, "tris": ts}

    assert contato_mesa([("slot1", "slot1", vs, ts)])["lados_mm"] == [0.0, 0.0]
    base = [p for p in imprimibilidade([corpo]) if p["codigo"] == "base_pequena"]
    assert base and "ponto" in base[0]["msg"]


def test_contato_mesa_mede_o_fundo():
    vs, ts = _caixa(0, 0, 0, 20, 30, 5)
    contato = contato_mesa([("slot1", "c", vs, ts)])

    assert contato == {"area_mm2": 600.0, "lados_mm": [20.0, 30.0], "altura_mm": 5.0}
    assert problemas_da_base(contato) == []


def test_relevo_menor_que_duas_camadas():
    base = _slot("slot1", _caixa(0, 0, 0, 60, 40, 3))
    relevo = _slot("slot2", _caixa(10, 10, 3, 20, 10, 0.1))

    assert ("detalhe_fino", "aviso") in _codigos(imprimibilidade([base, relevo]))


def test_slot_minusculo_so_em_multicor():
    base = _slot("slot1", _caixa(0, 0, 0, 60, 40, 3))
    pingo = _slot("slot2", _caixa(10, 10, 3, 5, 5, 1.2))

    codigos = {c for c, _ in _codigos(imprimibilidade([base, pingo]))}
    assert "slot_minusculo" in codigos
    assert "slot_minusculo" not in {c for c, _ in _codigos(imprimibilidade([base]))}


def test_pingo_do_i_e_ilha_pequena():
    base = _slot("slot1", _caixa(0, 0, 0, 60, 40, 3))
    letra = _slot("slot2", _caixa(10, 10, 3, 1.5, 1.5, 1.2), _caixa(20, 10, 3, 10, 10, 1.2))

    assert ("ilha_pequena", "aviso") in _codigos(imprimibilidade([base, letra]))


def test_sem_malhas_por_corpo_usa_o_slot():
    slot = _slot("slot1", _caixa(0, 0, 0, 60, 40, 3))
    del slot["malhas"]

    assert imprimibilidade([slot]) == []


def test_relatorio_do_montar_traz_a_lista_separada_dos_avisos(tmp_path):
    rel = montar_3mf([_slot("slot1", _caixa(0, 0, 0, 5, 5, 40))], str(tmp_path / "a.3mf"))

    assert rel["avisos"] == []
    assert {p["codigo"] for p in rel["imprimibilidade"]} >= {"base_pequena"}


@pytest.mark.parametrize("lado", [250])
def test_peca_grande_nao_trava(lado):
    inicio = time.perf_counter()
    imprimibilidade([_slot("slot1", _caixa(0, 0, 0, lado, lado, 3))])
    assert time.perf_counter() - inicio < 10


def test_validar_cli_le_o_bruto_do_fusion(tmp_path, capsys):
    import json

    import validar
    from test_agrupar_3mf import _corpo, _escrever_3mf

    arquivo = tmp_path / "bruto.3mf"
    _escrever_3mf(arquivo, [_corpo(1, "slot1_base", 0, 10), _corpo(2, "slot2_A", 1, 2, 20)])

    assert validar.main([str(arquivo), "--slots", "4"]) == 0
    rel = json.loads(capsys.readouterr().out)
    codigos = {p["codigo"] for p in rel["imprimibilidade"]}
    assert {"base_pequena", "slot_minusculo"} <= codigos  # cubos de 10 e 2 mm
    assert rel["avisos"] == len(rel["imprimibilidade"]) and rel["erros"] == 0
    assert rel["bandas_cor"]["camadas_multicor"] == 17  # cubo de 2 mm ao lado, na mesa


def test_validar_cli_entrada_invalida(tmp_path, capsys):
    import validar

    assert validar.main([str(tmp_path / "nada.3mf"), "--slots", "4"]) == 2


def test_bandas_relevo_por_cima_troca_uma_vez_so():
    base = _slot("slot1", _caixa(0, 0, 0, 60, 40, 3))
    letra = _slot("slot2", _caixa(10, 10, 3, 20, 10, 0.84))

    bandas = bandas_de_cor([base, letra])

    assert bandas == {"camadas": 32, "camadas_multicor": 0, "trocas_estimadas": 1,
                      "faixas_z": {"slot1": [[0.0, 3.0]], "slot2": [[3.0, 3.84]]}}


def test_bandas_pecas_lado_a_lado_trocam_em_toda_camada_comum():
    caixa = _slot("slot1", _caixa(0, 0, 0, 80, 60, 40.08))
    tampa = _slot("slot2", _caixa(90, 0, 0, 80, 60, 8.04))

    bandas = bandas_de_cor([caixa, tampa])

    assert bandas["camadas"] == 334
    assert bandas["camadas_multicor"] == 67
    assert bandas["trocas_estimadas"] == 67


def test_bandas_veem_o_buraco_entre_pedacos_do_mesmo_slot():
    """No 3MF agrupado o slot é uma malha só: a caixa dele cobriria o vão."""
    baixo_e_cima = _slot("slot1", _caixa(0, 0, 0, 20, 20, 1.2), _caixa(0, 0, 2.4, 20, 20, 1.2))
    meio = _slot("slot2", _caixa(0, 0, 1.2, 20, 20, 1.2))

    bandas = bandas_de_cor([baixo_e_cima, meio])

    assert bandas["faixas_z"]["slot1"] == [[0.0, 1.2], [2.4, 3.6]]
    assert bandas["camadas_multicor"] == 0
    assert bandas["trocas_estimadas"] == 2


def test_bandas_sem_malha():
    assert bandas_de_cor([]) == {"camadas": 0, "camadas_multicor": 0,
                                 "trocas_estimadas": 0, "faixas_z": {}}
