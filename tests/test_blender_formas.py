"""Contas puras das primitivas, da base plana e dos estilos do `blender_3mf.py`.

Rodam sem Blender: perfil, revolução fechada, corte da base e parâmetros dos estilos.
A malha de verdade, com modificadores, fica em `test_blender_real.py`.
"""

import math
from collections import Counter

import blender_3mf as b
import pytest
from agrupar_3mf import BASE_MIN_MM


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


def _fechada(verts, faces):
    usados = {i for f in faces for i in f}
    return set(_arestas(faces).values()) == {2} and usados == set(range(len(verts)))


@pytest.mark.parametrize(
    "perfil, fechado, volume",
    [
        (b.perfil_capsula(6, 30, aneis=24), False, math.pi * 36 * 18 + 4 / 3 * math.pi * 216),
        (b.perfil_capsula(10, 20, aneis=24), False, 4 / 3 * math.pi * 1000),  # esfera
        (b.perfil_cone(15, 8, 20, raio_borda=0), False, math.pi * 20 / 3 * (225 + 120 + 64)),
        (b.perfil_cone(15, 0, 20, raio_borda=0), False, math.pi * 225 * 20 / 3),
        (b.perfil_toro(20, 5, aneis=48), True, 2 * math.pi ** 2 * 20 * 25),
    ],
    ids=["capsula", "esfera", "tronco", "cone_ponta", "toro"],
)
def test_revolucao_fecha_e_tem_o_volume_certo(perfil, fechado, volume):
    verts, faces = b.revolucao(perfil, segmentos=128, fechado=fechado)

    assert _fechada(verts, faces)
    assert _volume(verts, faces) == pytest.approx(volume, rel=0.01)  # positivo: normal para fora


def test_cone_arredondado_perde_pouco_volume_e_fica_com_base_plana():
    reto = _volume(*b.revolucao(b.perfil_cone(15, 8, 20, raio_borda=0), 64))
    perfil = b.perfil_cone(15, 8, 20, raio_borda=2)
    verts, faces = b.revolucao(perfil, 64)

    assert _fechada(verts, faces)
    assert 0.9 * reto < _volume(verts, faces) < reto
    assert max(r for r, z in perfil if abs(z + 10) < 1e-9) == pytest.approx(15 - 2 / math.tan(
        math.atan2(20, 7) / 2), abs=1e-6)  # recuo da tangente no canto de baixo
    assert min(z for _, z in perfil) == -10 and max(z for _, z in perfil) == 10


def test_arredondar_canto_reto_vira_quarto_de_circulo():
    pontos = b.arredondar_perfil([(0, 0), (10, 0), (10, 10)], 2, passos=8)

    assert pontos[0] == (0, 0) and pontos[-1] == (10, 10)
    arco = pontos[1:-1]
    assert arco[0] == pytest.approx((8, 0)) and arco[-1] == pytest.approx((10, 2))
    assert all(math.dist(p, (8, 2)) == pytest.approx(2) for p in arco)


def test_arredondar_encolhe_o_raio_em_lado_curto():
    pontos = b.arredondar_perfil([(0, 0), (2, 0), (2, 10)], 5, passos=4)

    assert pontos[1] == pytest.approx((1, 0))  # metade do lado de 2 mm


@pytest.mark.parametrize(
    "perfil, fechado",
    [([(1, 0), (2, 1), (0, 2)], False), ([(0, 0), (0, 2)], False),
     ([(0, 0), (2, 0), (2, 2)], True)],
)
def test_revolucao_recusa_perfil_sem_polos_ou_no_eixo(perfil, fechado):
    with pytest.raises(ValueError):
        b.revolucao(perfil, fechado=fechado)


@pytest.mark.parametrize(
    "funcao, args",
    [(b.perfil_capsula, (5, 8)), (b.perfil_toro, (5, 5)), (b.perfil_cone, (0, 2, 5))],
)
def test_primitiva_recusa_medida_impossivel(funcao, args):
    with pytest.raises(ValueError):
        funcao(*args)


def test_secao_de_esfera_e_corte_para_base():
    verts, faces = b.revolucao(b.perfil_capsula(15, 30, aneis=32), 64)
    verts = [(x, y, z + 15) for x, y, z in verts]

    lx, ly = b.lados_da_secao(verts, faces, 15)
    assert lx == pytest.approx(30, abs=0.1) and ly == pytest.approx(30, abs=0.1)
    assert b.lados_da_secao(verts, faces, 40) == (0.0, 0.0)

    corte = b.corte_para_base(verts, faces)
    exato = 15 - math.sqrt(15 ** 2 - (BASE_MIN_MM / 2) ** 2)  # ~2,01 mm
    assert exato <= corte <= exato + 0.2
    assert min(b.lados_da_secao(verts, faces, corte)) >= BASE_MIN_MM


def test_corte_para_base_none_quando_a_peca_e_fina_demais():
    verts, faces = b.revolucao(b.perfil_capsula(5, 30), 32)

    assert b.corte_para_base(verts, faces) is None
    assert b.corte_para_base(verts, faces, lado_mm=6) is not None


def test_estilos_prontos():
    assert b.ESTILOS == ("low-poly", "liso", "facetado")
    low = b.parametros_estilo("low-poly", 30)
    assert low["modificadores"][0][1]["decimate_type"] == "DISSOLVE" and not low["liso"]
    liso = b.parametros_estilo("liso", 30)
    assert [t for t, _ in liso["modificadores"]] == ["SUBSURF", "REMESH"]
    assert liso["modificadores"][0][1]["levels"] == 2
    assert liso["voxel_mm"] == 0.25 and liso["liso"]
    assert b.parametros_estilo("liso", 200)["voxel_mm"] == 1.0
    assert b.parametros_estilo("facetado", 30)["modificadores"][0][1]["decimate_type"] \
        == "COLLAPSE"
    with pytest.raises(ValueError, match="low-poly"):
        b.parametros_estilo("cartoon", 30)
