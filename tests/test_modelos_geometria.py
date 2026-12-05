"""Contornos desenhados ponto a ponto nos modelos: polígonos simples, sem Fusion.

Carrega engrenagem.py e suporte_celular.py com um adsk falso e testa: sem ponto
repetido seguido, sem segmento de comprimento zero e sem cruzamento de arestas.
"""
import itertools
import math
import sys
import types
from pathlib import Path

import pytest

adsk = types.ModuleType("adsk")
adsk.core = types.SimpleNamespace()
adsk.fusion = types.SimpleNamespace(FeatureOperations=types.SimpleNamespace(
    NewBodyFeatureOperation=0, JoinFeatureOperation=1, CutFeatureOperation=2))
PASTA = Path(__file__).resolve().parents[1] / "skills" / "generate-bambu" / "modelos"


def carregar(nome, monkeypatch):
    for chave, valor in (("adsk", adsk), ("adsk.core", adsk.core), ("adsk.fusion", adsk.fusion)):
        monkeypatch.setitem(sys.modules, chave, valor)
    mod = types.ModuleType(nome)
    exec(compile((PASTA / f"{nome}.py").read_text(encoding="utf-8"), nome, "exec"), mod.__dict__)
    return mod


def cruza(a, b, c, d):
    def o(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def simples(pontos):
    n = len(pontos)
    arestas = [(pontos[i], pontos[(i + 1) % n]) for i in range(n)]
    assert all(math.dist(p, q) > 1e-4 for p, q in arestas), "aresta de comprimento zero"
    for (i, (a, b)), (j, (c, d)) in itertools.combinations(enumerate(arestas), 2):
        if abs(i - j) in (1, n - 1):
            continue
        assert not cruza(a, b, c, d), (i, j)
    return True



@pytest.mark.parametrize("modulo, dentes", [(2.0, 20), (1.0, 8), (1.5, 60), (3.0, 12), (2.0, 45)])
def test_engrenagem_tem_contorno_simples(monkeypatch, modulo, dentes):
    eng = carregar("engrenagem", monkeypatch)
    eng.MODULO, eng.DENTES = modulo, dentes

    pontos, ra = eng.perfil_dentes()

    assert len(pontos) >= 6 * dentes
    assert simples(pontos)
    assert max(math.hypot(*p) for p in pontos) <= ra + 1e-3
    assert ra == pytest.approx(modulo * dentes / 2 + modulo)


def test_suporte_tem_contorno_simples(monkeypatch):
    sup = carregar("suporte_celular", monkeypatch)
    a = math.radians(sup.ANGULO)
    w = sup.ESPESSURA / math.sin(a)
    xa = sup.ESPESSURA + sup.APOIO
    dx, dy = sup.ENCOSTO * math.cos(a), sup.ENCOSTO * math.sin(a)
    pontos = [(0, 0), (sup.PROFUNDIDADE, 0), (sup.PROFUNDIDADE, sup.ESPESSURA),
              (xa + w, sup.ESPESSURA), (xa + w + dx, sup.ESPESSURA + dy),
              (xa + dx, sup.ESPESSURA + dy), (xa, sup.ESPESSURA), (sup.ESPESSURA, sup.ESPESSURA),
              (sup.ESPESSURA, sup.BORDA), (0, sup.BORDA)]

    assert simples(pontos)
    assert xa + w + dx <= sup.PROFUNDIDADE  # o encosto não passa da base
