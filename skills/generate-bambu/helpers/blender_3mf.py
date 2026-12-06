"""Roda DENTRO do Blender: prepara a cena, valida e exporta o .3mf da peça.

Mesmo contrato do Fusion: cada cor é um objeto `slotN_descricao`, com material
`cor_#rrggbb`. A cor vem do nome do material, não do valor do nó, para não
passar pela conversão sRGB/linear. A malha é a avaliada, com modificadores aplicados.

Testado no Blender 5.2.3 LTS, com `--background` e sem interface.
"""

import json
import math
import sys
from pathlib import Path

try:
    import bmesh
    import bpy
except ImportError:  # fora do Blender só as contas puras funcionam (testes)
    bmesh = bpy = None

_HELPERS = Path(__file__).resolve().parent
sys.path.insert(0, str(_HELPERS.parent / "scripts"))
sys.path.insert(0, str(_HELPERS))

import config  # noqa: E402
from agrupar_3mf import PREFIXO_COR, RE_COR, RE_SLOT, montar_3mf  # noqa: E402

_VOLUME_MINIMO_MM3 = 1e-3


def _limites(max_slots, limite_mm):
    """Valor explícito vale; o que vier None sai da máquina configurada (config.py maquina)."""
    if max_slots is not None and limite_mm is not None:
        return max_slots, limite_mm, None
    limite_cfg, slots_cfg, aviso = config.limites_maquina()
    return (slots_cfg if max_slots is None else max_slots,
            float(limite_cfg) if limite_mm is None else limite_mm, aviso)


def preparar_cena():
    """Cena vazia em milímetros: 1 unidade do Blender vale 1 mm."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    unidades = bpy.context.scene.unit_settings
    unidades.system = "METRIC"
    unidades.length_unit = "MILLIMETERS"
    unidades.scale_length = 0.001


def colorir(objeto, hexcor):
    nome = PREFIXO_COR + hexcor.lower()
    material = bpy.data.materials.get(nome) or bpy.data.materials.new(nome)
    r, g, b = (int(hexcor[i:i + 2], 16) / 255 for i in (1, 3, 5))
    material.diffuse_color = (r, g, b, 1)
    objeto.data.materials.clear()
    objeto.data.materials.append(material)


def _malha(objeto):
    """(verts em mm no mundo, triângulos), com modificadores aplicados."""
    grafo = bpy.context.evaluated_depsgraph_get()
    avaliado = objeto.evaluated_get(grafo)
    malha = avaliado.to_mesh()
    malha.calc_loop_triangles()
    escala = bpy.context.scene.unit_settings.scale_length * 1000
    matriz = avaliado.matrix_world
    verts = [tuple(c * escala for c in matriz @ v.co) for v in malha.vertices]
    invertido = matriz.to_3x3().determinant() < 0
    tris = [tuple(reversed(t.vertices)) if invertido else tuple(t.vertices)
            for t in malha.loop_triangles]
    avaliado.to_mesh_clear()
    return verts, tris


def _medir(objeto):
    grafo = bpy.context.evaluated_depsgraph_get()
    avaliado = objeto.evaluated_get(grafo)
    malha = avaliado.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(malha)
    fechada = all(a.is_manifold for a in bm.edges) and all(a.is_contiguous for a in bm.edges)
    bmesh.ops.transform(bm, matrix=avaliado.matrix_world, verts=bm.verts)
    escala = bpy.context.scene.unit_settings.scale_length * 1000
    volume = abs(bm.calc_volume()) * escala ** 3
    bm.free()
    avaliado.to_mesh_clear()
    return fechada, volume


def _objetos():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def _slot(nome, max_slots):
    """Número do slot, ou None se o nome fugir do contrato."""
    m = RE_SLOT.match(nome)
    return int(m.group(1)) if m and 1 <= int(m.group(1)) <= max_slots else None


def _cor(objeto):
    return RE_COR.match(objeto.active_material.name) if objeto.active_material else None


def _volume_comum(a, b):
    """Volume da interseção: faces só encostadas dão zero, sobreposição dá volume."""
    grafo = bpy.context.evaluated_depsgraph_get()
    malha_a = bpy.data.meshes.new_from_object(a.evaluated_get(grafo))
    copia = bpy.data.objects.new("_comum", malha_a)
    copia.matrix_world = a.matrix_world
    bpy.context.collection.objects.link(copia)
    modificador = copia.modifiers.new("comum", "BOOLEAN")
    modificador.operation = "INTERSECT"
    modificador.object = b
    bpy.context.view_layer.update()
    try:
        return _medir(copia)[1]
    finally:
        malha = copia.data
        bpy.data.objects.remove(copia)
        bpy.data.meshes.remove(malha)


def validar(max_slots=None, limite_mm=None):
    """Mesmas perguntas do passo 1c. Devolve dict com `ok` e as listas `erros` e `avisos`.

    Sem argumentos, limite e slots vêm da máquina configurada; config ilegível cai nos
    limites da A1 e o motivo entra em `avisos`, sem reprovar a peça.
    """
    max_slots, limite_mm, aviso = _limites(max_slots, limite_mm)
    avisos = [aviso] if aviso else []
    corpos, erros, slots = {}, [], {}
    objetos = _objetos()
    if not objetos:
        erros.append("cena sem malha")
    for o in objetos:
        slot, cor = _slot(o.name, max_slots), _cor(o)
        fechada, volume = _medir(o)
        corpos[o.name] = {"fechada": fechada, "volume_mm3": round(volume, 2)}
        if slot is None:
            erros.append(f"{o.name}: nome fora do contrato slotN_descricao, N de 1 a {max_slots}")
        if not cor:
            erros.append(f"{o.name}: sem material {PREFIXO_COR}#rrggbb")
        if not fechada:
            erros.append(f"{o.name}: malha aberta ou não-manifold")
        if volume < _VOLUME_MINIMO_MM3:
            erros.append(f"{o.name}: volume zero")
        if slot is not None and cor and slots.setdefault(slot, cor.group(1)) != cor.group(1):
            erros.append(f"slot{slot}: corpos com cores diferentes")

    pontos = [v for o in objetos for v in _malha(o)[0]]
    total = [0.0, 0.0, 0.0]
    if pontos:
        total = [round(max(p[i] for p in pontos) - min(p[i] for p in pontos), 2) for i in range(3)]
    if any(v > limite_mm for v in total):
        erros.append(f"peça de {total} mm não cabe em {limite_mm:.0f} mm")

    interferencias = []
    for i, a in enumerate(objetos):
        for b in objetos[i + 1:]:
            if a.name.split("_")[0] != b.name.split("_")[0]:
                comum = _volume_comum(a, b)
                if comum > _VOLUME_MINIMO_MM3:
                    interferencias.append((a.name, b.name, round(comum, 3)))
    if interferencias:
        erros.append(f"cores sobrepostas: {interferencias}")
    return {"ok": not erros, "erros": erros, "avisos": avisos, "corpos": corpos,
            "total_mm": total, "n_slots": len(slots), "interferencias": interferencias}


def slots_da_cena(max_slots=None):
    if max_slots is None:
        max_slots = config.limites_maquina()[1]
    grupos = {}
    for o in _objetos():
        numero, cor = _slot(o.name, max_slots), _cor(o)
        if numero is None or not cor:
            raise ValueError(f"{o.name}: fora do contrato; rode validar()")
        slot = grupos.setdefault(numero, {
            "slot": f"slot{numero}", "cor": cor.group(1).upper() + "FF",
            "verts": [], "tris": [], "corpos": [],
        })
        verts, tris = _malha(o)
        base = len(slot["verts"])
        slot["verts"].extend(verts)
        slot["tris"].extend(tuple(i + base for i in t) for t in tris)
        slot["corpos"].append(o.name)
    return [grupos[n] for n in sorted(grupos)]


def salvar(caminho):
    bpy.ops.wm.save_as_mainfile(filepath=str(caminho))


def exportar(caminho, max_slots=None, limite_mm=None):
    """Grava o .3mf da peça, recusando cena que não passa na validação."""
    max_slots, limite_mm, _ = _limites(max_slots, limite_mm)
    resultado = validar(max_slots, limite_mm)
    if not resultado["ok"]:
        raise ValueError("; ".join(resultado["erros"]))
    return montar_3mf(slots_da_cena(max_slots), str(caminho), max_slots=max_slots)


def imprimir_json(dados):
    print("RESULTADO " + json.dumps(dados, ensure_ascii=False))


# --- Litofania: placa fina que mostra a imagem contra a luz -----------------------
# Escuro fica grosso (segura a luz), claro fica fino. Abaixo de 0,6 mm a placa fura ou
# não sai; acima de ~3 mm a luz não atravessa. Passo de 0,2 mm já passa do que o bico
# de 0,4 mm desenha: malha mais fina só pesa.

LITO_MINIMO_MM = 0.8
LITO_MAXIMO_MM = 3.0
LITO_MINIMO_ACEITO_MM = 0.6
LITO_MOLDURA_MM = 3.0
LITO_MOLDURA_MINIMA_MM = 1.0
LITO_MM_POR_PIXEL = 0.2
LITO_MAX_VERTICES = 800_000


def medidas_litofania(pixels, largura_mm, minimo=LITO_MINIMO_MM, maximo=LITO_MAXIMO_MM,
                      moldura_mm=LITO_MOLDURA_MM, mm_por_pixel=LITO_MM_POR_PIXEL,
                      cilindro=False, max_vertices=LITO_MAX_VERTICES):
    """Conta pura: tamanho da imagem, da peça e da malha. Recusa medida que não imprime.

    `pixels` é (largura, altura) da imagem; `largura_mm` é a largura da imagem, sem a
    moldura. No cilindro, a largura com a moldura vira a volta inteira.
    """
    px_l, px_a = (int(p) for p in pixels)
    if px_l < 2 or px_a < 2:
        raise ValueError(f"imagem de {px_l}x{px_a} px: pequena demais")
    if largura_mm <= 0:
        raise ValueError("largura_mm precisa ser positiva")
    if minimo < LITO_MINIMO_ACEITO_MM:
        raise ValueError(f"mínimo de {minimo} mm fura: use pelo menos {LITO_MINIMO_ACEITO_MM} mm")
    if maximo <= minimo:
        raise ValueError("máximo precisa ser maior que o mínimo")
    if moldura_mm < LITO_MOLDURA_MINIMA_MM:
        raise ValueError(f"moldura de pelo menos {LITO_MOLDURA_MINIMA_MM} mm segura a borda")
    if mm_por_pixel <= 0:
        raise ValueError("mm_por_pixel precisa ser positivo")

    imagem = (largura_mm, largura_mm * px_a / px_l)
    total = (imagem[0] + 2 * moldura_mm, imagem[1] + 2 * moldura_mm)
    # Mais fino que o pixel não traz detalhe; mais fino que mm_por_pixel só pesa.
    passo = max(mm_por_pixel, largura_mm / px_l)
    while True:
        nx, ny = (max(1, math.ceil(t / passo - 1e-9)) for t in total)
        colunas = nx if cilindro else nx + 1
        vertices = 2 * colunas * (ny + 1)
        if vertices <= max_vertices:
            break
        passo *= 1.05
    medidas = {
        "pixels": [px_l, px_a], "imagem_mm": [round(v, 3) for v in imagem],
        "desenvolvido_mm": [round(v, 3) for v in total],
        "minimo": minimo, "maximo": maximo, "moldura_mm": moldura_mm,
        "passo_mm": round(passo, 4), "celulas": [nx, ny], "vertices": vertices,
        "cilindro": bool(cilindro),
    }
    if cilindro:
        raio = total[0] / (2 * math.pi)
        medidas.update(raio_externo=round(raio, 3), raio_interno=round(raio - maximo, 3),
                       total_mm=[round(2 * raio, 2)] * 2 + [round(total[1], 2)])
        if raio - maximo <= 0:
            raise ValueError("cilindro estreito demais para a espessura: aumente a largura")
    else:
        medidas["total_mm"] = [round(total[0], 2), round(total[1], 2), maximo]
    return medidas


def grade_litofania(medidas):
    """Conta pura: sólido fechado na espessura máxima, antes do Displace.

    Devolve `verts`, `faces`, `uvs` (um por vértice) e `n_topo`: os primeiros `n_topo`
    vértices são a face da imagem, os únicos que o Displace afunda. O UV põe a imagem
    em 0..1 e a moldura fora disso; com a textura em CLIP a moldura lê preto e fica na
    espessura máxima. No cilindro as colunas fecham a volta, sem costura nem parede.
    """
    nx, ny = medidas["celulas"]
    largura, altura = medidas["desenvolvido_mm"]
    img_l, img_a = medidas["imagem_mm"]
    m, maximo = medidas["moldura_mm"], medidas["maximo"]
    cilindro = medidas["cilindro"]
    colunas = nx if cilindro else nx + 1
    n_topo = colunas * (ny + 1)

    def idx(i, j, topo=True):
        return (0 if topo else n_topo) + j * colunas + (i % colunas)

    plano = [(i * largura / nx, j * altura / ny) for j in range(ny + 1) for i in range(colunas)]
    uvs = [((s - m) / img_l, (t - m) / img_a) for s, t in plano] * 2
    if cilindro:
        r_in = medidas["raio_interno"]
        verts = []
        for prof in (maximo, 0.0):
            for s, t in plano:
                ang = 2 * math.pi * s / largura
                verts.append(((r_in + prof) * math.cos(ang), (r_in + prof) * math.sin(ang), t))
    else:
        verts = ([(s - largura / 2, t - altura / 2, maximo) for s, t in plano]
                 + [(s - largura / 2, t - altura / 2, 0.0) for s, t in plano])

    faces = []
    for j in range(ny):
        for i in range(nx):
            faces.append((idx(i, j), idx(i + 1, j), idx(i + 1, j + 1), idx(i, j + 1)))
            faces.append((idx(i, j, False), idx(i, j + 1, False),
                          idx(i + 1, j + 1, False), idx(i + 1, j, False)))
    for i in range(nx):
        faces.append((idx(i, 0, False), idx(i + 1, 0, False), idx(i + 1, 0), idx(i, 0)))
        faces.append((idx(i + 1, ny, False), idx(i, ny, False), idx(i, ny), idx(i + 1, ny)))
    if not cilindro:
        for j in range(ny):
            faces.append((idx(0, j + 1, False), idx(0, j, False), idx(0, j), idx(0, j + 1)))
            faces.append((idx(nx, j, False), idx(nx, j + 1, False),
                          idx(nx, j + 1), idx(nx, j)))
    return {"verts": verts, "faces": faces, "uvs": uvs, "n_topo": n_topo}


def litofania(imagem, largura_mm=100.0, minimo=LITO_MINIMO_MM, maximo=LITO_MAXIMO_MM,
              moldura_mm=LITO_MOLDURA_MM, mm_por_pixel=LITO_MM_POR_PIXEL, cilindro=False,
              nome="slot1_litofania", cor="#ffffff"):
    """Litofania da imagem do usuário: plano (ou cilindro) subdividido + Displace.

    Altura pelo brilho invertido: preto na espessura `maximo`, branco em `minimo`. A
    imagem se lê do lado do relevo (no cilindro, por fora). Devolve (objeto, medidas).
    """
    import numpy as np  # vem com o Blender

    figura = bpy.data.images.load(str(imagem), check_existing=True)
    figura.colorspace_settings.name = "Non-Color"  # brilho como está no arquivo
    medidas = medidas_litofania(tuple(figura.size), largura_mm, minimo, maximo, moldura_mm,
                                mm_por_pixel, cilindro)
    grade = grade_litofania(medidas)

    malha = bpy.data.meshes.new(nome)
    malha.from_pydata(grade["verts"], [], grade["faces"])
    camada_uv = malha.uv_layers.new(name="UVMap")
    indices = np.empty(len(malha.loops), dtype=np.int32)
    malha.loops.foreach_get("vertex_index", indices)
    uvs = np.asarray(grade["uvs"], dtype=np.float32)
    camada_uv.data.foreach_set("uv", uvs[indices].ravel())
    malha.validate()

    objeto = bpy.data.objects.new(nome, malha)
    bpy.context.collection.objects.link(objeto)
    objeto.vertex_groups.new(name="relevo").add(range(grade["n_topo"]), 1.0, "REPLACE")

    textura = bpy.data.textures.new(nome, "IMAGE")
    textura.image = figura
    textura.extension = "CLIP"  # fora da imagem lê preto: moldura na espessura máxima
    deslocar = objeto.modifiers.new("litofania", "DISPLACE")
    deslocar.texture = textura
    deslocar.texture_coords = "UV"
    deslocar.uv_layer = camada_uv.name
    deslocar.direction = "NORMAL" if cilindro else "Z"
    deslocar.space = "LOCAL"
    deslocar.vertex_group = "relevo"
    deslocar.mid_level = 0.0
    deslocar.strength = -(maximo - minimo)  # branco afunda até o mínimo
    colorir(objeto, cor)
    bpy.context.view_layer.update()
    return objeto, medidas
