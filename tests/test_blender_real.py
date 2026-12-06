r"""Receitas de blender-api.md contra o Blender de verdade (opt-in).

    BLENDER_EXE=D:\Blender\blender.exe

Roda com --background, sem janela. Com BAMBU_STUDIO_EXE definida, também fatia no
computador. Nada aqui fala com a impressora.
"""

import json
import os
import subprocess
from pathlib import Path

import config as cfg
import fatiar as ft
import pytest
from conftest import SKILL

EXE = os.environ.get("BLENDER_EXE")
BAMBU = os.environ.get("BAMBU_STUDIO_EXE")

pytestmark = pytest.mark.skipif(
    not (EXE and Path(EXE).is_file()),
    reason="defina BLENDER_EXE para rodar contra o Blender real",
)

CABECALHO = f"""
import sys
sys.path.insert(0, {str(SKILL / "helpers")!r})
import bmesh, bpy
from mathutils import Matrix
import blender_3mf as b

CAMADA = 0.12

def caixa(nome, x, y, z, cor, sx=10, sy=10, sz=2):
    malha = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(x, y, z + sz / 2), verts=bm.verts)
    bm.to_mesh(malha)
    bm.free()
    o = bpy.data.objects.new(nome, malha)
    bpy.context.collection.objects.link(o)
    b.colorir(o, cor)
    return o

def esfera(nome, raio, centro, cor, escala=(1, 1, 1), sub=3):
    malha = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=raio,
                               matrix=Matrix.Translation(centro) @ Matrix.Diagonal((*escala, 1)))
    bm.to_mesh(malha)
    bm.free()
    o = bpy.data.objects.new(nome, malha)
    bpy.context.collection.objects.link(o)
    b.colorir(o, cor)
    return o

b.preparar_cena()
"""


def rodar(tmp_path, corpo):
    script = tmp_path / "peca.py"
    script.write_text(CABECALHO + corpo, encoding="utf-8")
    r = subprocess.run(
        [EXE, "--background", "--factory-startup", "--python-exit-code", "1",
         "--python", str(script)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
    )
    linhas = [li for li in r.stdout.splitlines() if li.startswith("RESULTADO ")]
    assert r.returncode == 0 and linhas, r.stdout[-1500:] + r.stderr[-1500:]
    return json.loads(linhas[-1][len("RESULTADO "):])


def test_faces_encostadas_passam(tmp_path):
    r = rodar(tmp_path, """
caixa("slot1_base", 0, 0, 0, "#e8b647")
caixa("slot2_relevo", 0, 0, 2, "#1a73e8", 5, 5, 1)
b.imprimir_json(b.validar())
""")

    assert r["ok"], r
    assert r["total_mm"] == [10, 10, 3]
    assert r["n_slots"] == 2
    assert r["apoio"] == {"slot1_base": 100, "slot2_relevo": 100}


def test_cores_sobrepostas_falham(tmp_path):
    r = rodar(tmp_path, """
caixa("slot1_base", 0, 0, 0, "#e8b647")
caixa("slot2_relevo", 0, 0, 1, "#1a73e8", 5, 5, 2)
b.imprimir_json(b.validar())
""")

    assert not r["ok"]
    assert r["interferencias"][0][2] == pytest.approx(25, abs=0.1)


def test_mesmo_slot_pode_sobrepor(tmp_path):
    r = rodar(tmp_path, """
caixa("slot1_a", 0, 0, 0, "#e8b647")
caixa("slot1_b", 2, 0, 0, "#e8b647")
b.imprimir_json(b.validar())
""")

    assert r["interferencias"] == []


# apoio (D4, #53): relevo de 4 × 4 mm sobre a base de 10 × 10 (x de -5 a 5)
@pytest.mark.parametrize("x, pct, nivel", [(4, 75, "avisos"), (5.6, 35, "erros"),
                                            (9, 0, "erros")])
def test_relevo_para_fora_da_base_perde_apoio(tmp_path, x, pct, nivel):
    r = rodar(tmp_path, f"""
caixa("slot1_base", 0, 0, 0, "#e8b647")
caixa("slot2_relevo", {x}, 0, 2, "#1a73e8", 4, 4, 1)
b.imprimir_json(b.validar())
""")

    assert r["apoio"]["slot2_relevo"] == pct
    assert r["ok"] is (nivel == "avisos")
    assert any(f"slot2_relevo: {100 - pct}% do fundo sem apoio a 2.00 mm da mesa" in m
               for m in r[nivel]), r


@pytest.mark.parametrize(
    "corpo, erro",
    [
        ('caixa("cubo", 0, 0, 0, "#e8b647")', "contrato"),
        ('caixa("slot5_x", 0, 0, 0, "#e8b647")', "contrato"),
        ('o = caixa("slot1_x", 0, 0, 0, "#e8b647"); o.data.materials.clear()', "cor_"),
        ('caixa("slot1_x", 0, 0, 0, "#e8b647", 300, 10, 2)', "não cabe"),
        ('o = caixa("slot1_x", 0, 0, 0, "#e8b647"); bm = bmesh.new(); bm.from_mesh(o.data); '
         'bmesh.ops.delete(bm, geom=list(bm.faces)[:1], context="FACES_ONLY"); '
         'bm.to_mesh(o.data); bm.free()', "não-manifold"),
    ],
)
def test_validacao_recusa(tmp_path, corpo, erro):
    r = rodar(tmp_path, corpo + "\nb.imprimir_json(b.validar())\n")

    assert not r["ok"]
    assert any(erro in e for e in r["erros"]), r["erros"]


def test_limite_vem_da_maquina_configurada(tmp_path, monkeypatch):
    """A1 mini (175 mm): peça de 200 mm para no Blender, não só no fatiar.py."""
    arquivo = tmp_path / "config.json"
    cfg.escolher_maquina("A1 mini", arquivo)
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(arquivo))

    r = rodar(tmp_path, """
caixa("slot1_x", 0, 0, 0, "#e8b647", 200, 20, 2)
b.imprimir_json(b.validar())
""")

    assert not r["ok"]
    assert any("não cabe em 175 mm" in e for e in r["erros"]), r["erros"]
    assert r["avisos"] == []


def test_exportar_recusa_cena_invalida(tmp_path):
    r = rodar(tmp_path, """
caixa("cubo", 0, 0, 0, "#e8b647")
try:
    b.exportar(r"X")
except ValueError as e:
    b.imprimir_json(str(e))
""")

    assert "contrato" in r


def test_modificador_entra_na_malha_exportada(tmp_path):
    saida = tmp_path / "m.3mf"
    r = rodar(tmp_path, f"""
o = caixa("slot1_x", 0, 0, 0, "#e8b647")
o.modifiers.new("s", "BEVEL")
b.imprimir_json(b.exportar(r"{saida}"))
""")

    assert r["objetos"][0]["triangulos"] > 12
    assert r["tudo_fechado"]


def test_bicho_low_poly_ate_o_fatiado(tmp_path):
    """Organico de 2 cores: olho encaixado no corpo por booleana."""
    saida = tmp_path / "bicho.3mf"
    blend = tmp_path / "bicho.blend"
    r = rodar(tmp_path, f"""
corpo = esfera("slot1_corpo", 15, (0, 0, 15), "#e8b647", (1, .8, 1))
cabeca = esfera("slot1_cabeca", 9, (12, 0, 25), "#e8b647")
corta = corpo.modifiers.new("chao", "BOOLEAN")
olhos = [esfera(f"slot2_olho_{{i}}", 2, (19, s * 4, 27), "#222222", sub=2)
         for i, s in enumerate((-1, 1))]
for fonte in olhos:
    m = cabeca.modifiers.new(fonte.name, "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.object = fonte
corpo.modifiers.remove(corta)
m = corpo.modifiers.new("cabeca", "BOOLEAN")
m.operation = "DIFFERENCE"
m.object = cabeca
bpy.context.view_layer.update()
v = b.validar()
b.salvar(r"{blend}")
b.imprimir_json({{"validacao": v, "exportado": b.exportar(r"{saida}")}})
""")

    assert r["validacao"]["ok"], r["validacao"]["erros"]
    assert r["exportado"]["tudo_fechado"]
    assert blend.is_file()
    if not (BAMBU and Path(BAMBU).is_file()):
        return
    config = json.loads(json.dumps(cfg.PADRAO))
    fatiado = ft.processar(saida, config, {"exe": BAMBU, "versao": None})
    assert [f["slot"] for f in fatiado["filamentos"]] == ["slot1", "slot2"]
    assert all(f["g"] > 0 for f in fatiado["filamentos"])


LITOFANIA = """
import math

def faixas(caminho):
    # Imagem gerada aqui mesmo: preto | cinza 50% | branco, 60x20 px.
    img = bpy.data.images.new("faixas", 60, 20, alpha=False)
    px = []
    for _ in range(20):
        for x in range(60):
            c = 0.0 if x < 20 else (0.5 if x < 40 else 1.0)
            px += [c, c, c, 1.0]
    img.pixels = px
    img.filepath_raw = caminho
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)

def espessura_por_faixa(verts, n_topo, posicao):
    faixas_s = {"preto": (5, 21), "cinza": (25, 41), "branco": (45, 61)}
    saida = {}
    for nome, (a, c) in faixas_s.items():
        vals = [prof for s, t, prof in (posicao(v) for v in verts[:n_topo])
                if a < s < c and 6 < t < 20]
        saida[nome] = [round(min(vals), 3), round(max(vals), 3)]
    return saida
"""


@pytest.mark.parametrize("cilindro", [False, True])
def test_litofania_espessura_segue_o_brilho(tmp_path, cilindro):
    imagem = tmp_path / "faixas.png"
    r = rodar(tmp_path, LITOFANIA + f"""
faixas(r"{imagem}")
o, m = b.litofania(r"{imagem}", largura_mm=60, cilindro={cilindro}, mm_por_pixel=0.5)
verts = b._malha(o)[0]
if m["cilindro"]:
    def posicao(v):
        ang = math.atan2(v[1], v[0]) % (2 * math.pi)
        return (ang / (2 * math.pi) * m["desenvolvido_mm"][0], v[2],
                math.hypot(v[0], v[1]) - m["raio_interno"])
else:
    def posicao(v):
        return (v[0] + m["desenvolvido_mm"][0] / 2, v[1] + m["desenvolvido_mm"][1] / 2, v[2])
moldura = [posicao(v)[2] for v in verts[:len(verts) // 2] if posicao(v)[1] < 2]
b.imprimir_json({{"validacao": b.validar(), "medidas": m, "nomes": [o.name],
                 "faixas": espessura_por_faixa(verts, len(verts) // 2, posicao),
                 "moldura": [round(min(moldura), 3), round(max(moldura), 3)]}})
""")

    v, m, faixas = r["validacao"], r["medidas"], r["faixas"]
    assert v["ok"], v["erros"]
    assert r["nomes"] == ["slot1_litofania"]
    assert v["total_mm"] == pytest.approx(m["total_mm"], abs=0.15)
    assert faixas["preto"] == pytest.approx([3.0, 3.0], abs=0.01)
    assert faixas["branco"] == pytest.approx([0.8, 0.8], abs=0.01)
    assert faixas["cinza"] == pytest.approx([1.9, 1.9], abs=0.02)
    assert r["moldura"] == pytest.approx([3.0, 3.0], abs=0.01)


def test_esfera_avisa_e_aplainar_base_resolve(tmp_path):
    saida = tmp_path / "bola.3mf"
    r = rodar(tmp_path, f"""
bola = b.esfera("slot1_bola", 15, (0, 0, 15), "#e8b647")
antes = b.validar()
corte = b.aplainar_base(bola)
depois = b.validar()
b.imprimir_json({{"antes": antes, "corte": corte, "depois": depois,
                 "exportado": b.exportar(r"{saida}")}})
""")

    antes, depois = r["antes"], r["depois"]
    assert antes["ok"] and antes["base"]["area_mm2"] == 0
    assert any("ponto" in a for a in antes["avisos"]), antes["avisos"]
    assert 2.0 <= r["corte"] <= 2.6
    assert depois["ok"] and depois["avisos"] == [], depois
    assert min(depois["base"]["lados_mm"]) >= 15
    assert list(depois["corpos"]) == ["slot1_bola"]  # o cortador fica fora
    assert depois["total_mm"][2] == pytest.approx(30 - r["corte"], abs=0.01)
    assert [o["slot"] for o in r["exportado"]["objetos"]] == ["slot1"]
    assert r["exportado"]["tudo_fechado"]


def test_primitivas_fecham_e_validam(tmp_path):
    r = rodar(tmp_path, """
import math
pecas = {
    "capsula": (lambda: b.capsula("slot1_c", 6, 30, (0, 0, 15), "#e8b647", 64, 16),
                math.pi * 36 * 18 + 4 / 3 * math.pi * 216),
    "cone": (lambda: b.cone_arredondado("slot1_c", 15, 8, 20, (0, 0, 10), "#e8b647", 0, 96),
             math.pi * 20 / 3 * (225 + 120 + 64)),
    "toro": (lambda: b.toro("slot1_c", 20, 5, (0, 0, 5), "#e8b647", 96, 32),
             2 * math.pi ** 2 * 20 * 25),
    "caixa": (lambda: b.caixa_arredondada("slot1_c", (30, 20, 10), (0, 0, 5), "#e8b647", 2), None),
}
saida = {}
for nome, (criar, esperado) in pecas.items():
    b.preparar_cena()
    criar()
    v = b.validar()
    saida[nome] = {"v": v, "esperado": esperado}
b.imprimir_json(saida)
""")

    for nome, item in r.items():
        v = item["v"]
        assert v["ok"], (nome, v["erros"])
        assert v["corpos"]["slot1_c"]["fechada"], nome
        if item["esperado"]:
            assert v["corpos"]["slot1_c"]["volume_mm3"] == pytest.approx(item["esperado"],
                                                                         rel=0.01), nome
    assert r["caixa"]["v"]["total_mm"] == [30, 20, 10]
    assert r["caixa"]["v"]["base"]["lados_mm"] == pytest.approx([26, 16], abs=0.01)  # bevel 2
    assert 30 * 20 * 10 * 0.95 < r["caixa"]["v"]["corpos"]["slot1_c"]["volume_mm3"] < 6000
    assert min(r["capsula"]["v"]["base"]["lados_mm"]) < 5  # a ponta redonda mal encosta
    assert r["capsula"]["v"]["avisos"]
    assert r["cone"]["v"]["avisos"] == []


def test_espelhar_solda_a_metade_dos_dois_lados(tmp_path):
    r = rodar(tmp_path, """
saida = {}
for lado in (1, -1):
    b.preparar_cena()
    orelha = b.esfera("slot1_orelha", 5, (lado * 3, 0, 5), "#e8b647")
    b.espelhar(orelha)
    vs = b._malha(orelha)[0]
    saida[str(lado)] = {"v": b.validar(), "x": [min(p[0] for p in vs), max(p[0] for p in vs)]}
b.imprimir_json(saida)
""")

    for lado, item in r.items():
        assert item["v"]["ok"], (lado, item["v"]["erros"])
        assert item["v"]["corpos"]["slot1_orelha"]["fechada"]
        assert item["x"] == pytest.approx([-8, 8], abs=0.01), lado
    assert r["1"]["v"]["corpos"] == r["-1"]["v"]["corpos"]


def test_estilos_prontos_com_base_plana(tmp_path):
    r = rodar(tmp_path, """
saida = {}
for nome in b.ESTILOS:
    b.preparar_cena()
    corpo = b.esfera("slot1_corpo", 15, (0, 0, 15), "#e8b647", sub=4)
    b.esfera("slot1_orelha", 5, (10, 0, 27), "#e8b647", sub=4)
    antes = len(b._malha(corpo)[1])
    b.estilo(corpo, nome)
    tris = len(b._malha(corpo)[1])
    b.aplainar_base(corpo)
    saida[nome] = {"v": b.validar(), "antes": antes, "tris": tris,
                   "mods": [m.type for m in corpo.modifiers]}
b.imprimir_json(saida)
""")

    for nome, item in r.items():
        v = item["v"]
        assert v["ok"] and v["avisos"] == [], (nome, v)
        assert min(v["base"]["lados_mm"]) >= 15, nome
        assert item["mods"][-1] == "BOOLEAN", nome  # a base vem por último
    assert r["low-poly"]["tris"] < r["low-poly"]["antes"] / 2
    assert r["facetado"]["tris"] < r["facetado"]["antes"] / 4
    assert r["liso"]["tris"] > r["liso"]["antes"]
