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
caixa("slot1_x", 0, 0, 0, "#e8b647", 200, 10, 2)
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
