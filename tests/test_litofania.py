"""Contas da litofania em `helpers/blender_3mf.py`, que rodam fora do Blender.

O helper importa sem `bpy`: medida, resolução e a grade fechada se conferem aqui. A
malha deslocada de verdade fica em `test_blender_real.py`.
"""

import math
from collections import Counter

import blender_3mf as b
import pytest


def _arestas(faces):
    contagem = Counter()
    for f in faces:
        for a, c in zip(f, f[1:] + f[:1], strict=True):
            contagem[(min(a, c), max(a, c))] += 1
    return contagem


def _volume(verts, faces):
    total = 0.0
    for f in faces:
        p0 = verts[f[0]]
        for p1, p2 in zip((verts[i] for i in f[1:-1]), (verts[i] for i in f[2:]), strict=True):
            total += (p0[0] * (p1[1] * p2[2] - p1[2] * p2[1])
                      - p0[1] * (p1[0] * p2[2] - p1[2] * p2[0])
                      + p0[2] * (p1[0] * p2[1] - p1[1] * p2[0])) / 6
    return total


def test_importa_fora_do_blender():
    assert b.bpy is None
    assert b.LITO_MINIMO_ACEITO_MM == 0.6
    assert 0.6 <= b.LITO_MINIMO_MM <= 0.8
    assert b.LITO_MAXIMO_MM == pytest.approx(3.0)


def test_plano_mantem_proporcao_e_soma_moldura():
    m = b.medidas_litofania((1000, 500), 100, moldura_mm=3)

    assert m["imagem_mm"] == [100, 50]
    assert m["total_mm"] == [106, 56, 3.0]
    assert m["passo_mm"] == pytest.approx(0.2)
    assert m["celulas"] == [530, 280]


def test_imagem_pequena_nao_ganha_malha_mais_fina_que_o_pixel():
    m = b.medidas_litofania((50, 25), 100)

    assert m["passo_mm"] == pytest.approx(2.0)


def test_resolucao_limitada_a_0_2_mm_por_pixel():
    m = b.medidas_litofania((4000, 3000), 100)

    assert m["passo_mm"] == pytest.approx(0.2)
    assert m["celulas"][0] == math.ceil(106 / 0.2)


def test_malha_pesada_engrossa_o_passo():
    m = b.medidas_litofania((4000, 4000), 240)

    assert m["vertices"] <= b.LITO_MAX_VERTICES
    assert m["passo_mm"] > 0.2


def test_cilindro_fecha_a_volta_com_a_largura_total():
    m = b.medidas_litofania((600, 400), 150, cilindro=True)

    assert m["raio_externo"] == pytest.approx(156 / (2 * math.pi), abs=1e-3)
    assert m["raio_interno"] == pytest.approx(m["raio_externo"] - 3.0, abs=1e-3)
    assert m["total_mm"][2] == pytest.approx(106)


@pytest.mark.parametrize(("kwargs", "erro"), [
    ({"minimo": 0.4}, "fura"),
    ({"maximo": 0.7}, "maior que o mínimo"),
    ({"moldura_mm": 0.5}, "moldura"),
    ({"largura_mm": 0}, "positiva"),
    ({"mm_por_pixel": 0}, "positivo"),
    ({"pixels": (1, 100)}, "pequena"),
    ({"largura_mm": 10, "cilindro": True}, "estreito"),
])
def test_recusa_medida_que_nao_imprime(kwargs, erro):
    args = {"pixels": (100, 100), "largura_mm": 50, **kwargs}
    with pytest.raises(ValueError, match=erro):
        b.medidas_litofania(**args)


@pytest.mark.parametrize("cilindro", [False, True])
def test_grade_e_fechada_e_com_volume(cilindro):
    m = b.medidas_litofania((20, 10), 40, cilindro=cilindro, mm_por_pixel=2)
    g = b.grade_litofania(m)

    assert set(_arestas(g["faces"]).values()) == {2}
    assert len(g["verts"]) == len(g["uvs"]) == 2 * g["n_topo"] == m["vertices"]
    volume = _volume(g["verts"], g["faces"])
    assert volume > 0, "normais para dentro"
    if cilindro:
        r_e, r_i, h = m["raio_externo"], m["raio_interno"], m["desenvolvido_mm"][1]
        anel = math.pi * (r_e ** 2 - r_i ** 2) * h
        assert volume == pytest.approx(anel, rel=0.02)
    else:
        largura, altura, espessura = m["total_mm"]
        assert volume == pytest.approx(largura * altura * espessura)


def test_uv_poe_a_imagem_em_0_1_e_a_moldura_fora():
    m = b.medidas_litofania((20, 10), 40, moldura_mm=4, mm_por_pixel=2)
    g = b.grade_litofania(m)
    topo = list(zip(g["verts"][:g["n_topo"]], g["uvs"][:g["n_topo"]], strict=True))

    for (x, y, z), (u, v) in topo:
        assert z == m["maximo"]
        na_imagem = 0 <= u <= 1 and 0 <= v <= 1
        if abs(x) < 20 - 1e-6 and abs(y) < 10 - 1e-6:
            assert na_imagem, (x, y, u, v)
        elif abs(x) > 20 + 1e-6 or abs(y) > 10 + 1e-6:
            assert not na_imagem, (x, y, u, v)
