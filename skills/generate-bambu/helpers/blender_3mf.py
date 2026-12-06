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
    from mathutils import Matrix
except ImportError:  # fora do Blender só as contas puras funcionam (testes)
    bmesh = bpy = Matrix = None

_HELPERS = Path(__file__).resolve().parent
sys.path.insert(0, str(_HELPERS.parent / "scripts"))
sys.path.insert(0, str(_HELPERS))

import config  # noqa: E402
from agrupar_3mf import (  # noqa: E402
    BASE_MIN_MM,
    CAMADA_MM,
    PREFIXO_COR,
    RE_COR,
    RE_SLOT,
    area_do_fundo,
    contato_mesa,
    montar_3mf,
    problema_apoio,
    problemas_da_base,
)

_VOLUME_MINIMO_MM3 = 1e-3
_CORTADOR = "generate_bambu_cortador"  # objeto auxiliar de booleana: fica fora da peça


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
    return [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.get(_CORTADOR)]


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


def _remover(objeto):
    malha = objeto.data
    bpy.data.objects.remove(objeto)
    bpy.data.meshes.remove(malha)


def _caixa_em_mm(verts):
    return ([min(v[i] for v in verts) for i in range(3)],
            [max(v[i] for v in verts) for i in range(3)])


def _area_apoiada(objeto, outros, verts, camada=CAMADA_MM):
    """Área (mm²) do fundo de `objeto` que está sobre os `outros`.

    Uma cópia desce uma camada; a fatia dela entre z0 - camada e z0 - camada/2 (a
    primeira meia camada do corpo, já descida) cruza com cada um de baixo em
    _volume_comum(): volume ÷ (camada/2) = área apoiada. Meia camada evita face
    coplanar com o topo de quem apoia. `verts` é a malha do objeto em mm.
    """
    if not outros:
        return 0.0
    escala = bpy.context.scene.unit_settings.scale_length * 1000   # mm por unidade
    (x0, y0, z0), (x1, y1, _) = _caixa_em_mm(verts)
    grafo = bpy.context.evaluated_depsgraph_get()
    copia = bpy.data.objects.new("_apoio", bpy.data.meshes.new_from_object(
        objeto.evaluated_get(grafo)))
    copia[_CORTADOR] = True
    copia.matrix_world = Matrix.Translation((0, 0, -camada / escala)) @ objeto.matrix_world
    malha = bpy.data.meshes.new("_apoio_faixa")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=((x1 - x0 + 2) / escala, (y1 - y0 + 2) / escala,
                             1.5 * camada / escala), verts=bm.verts)
    bmesh.ops.translate(bm, vec=((x0 + x1) / 2 / escala, (y0 + y1) / 2 / escala,
                                 (z0 - 1.25 * camada) / escala), verts=bm.verts)
    bm.to_mesh(malha)
    bm.free()
    faixa = bpy.data.objects.new("_apoio_faixa", malha)
    faixa[_CORTADOR] = True
    for o in (copia, faixa):
        bpy.context.collection.objects.link(o)
    modificador = copia.modifiers.new("faixa", "BOOLEAN")
    modificador.operation = "INTERSECT"
    modificador.object = faixa
    bpy.context.view_layer.update()
    grafo = bpy.context.evaluated_depsgraph_get()
    fatia = bpy.data.objects.new("_apoio_fatia", bpy.data.meshes.new_from_object(
        copia.evaluated_get(grafo)))
    fatia[_CORTADOR] = True
    fatia.matrix_world = copia.matrix_world
    bpy.context.collection.objects.link(fatia)
    _remover(copia)
    _remover(faixa)
    bpy.context.view_layer.update()
    try:
        return sum(_volume_comum(fatia, o) for o in outros) / (camada / 2)
    finally:
        _remover(fatia)


def _apoio(objetos, malhas, camada=CAMADA_MM):
    """{nome: % do fundo apoiado} e a lista de problema_apoio() dos que ficam abaixo."""
    caixas = {nome: _caixa_em_mm(vs) for nome, (vs, _) in malhas.items() if vs}
    if not caixas:
        return {}, []
    mesa = min(mn[2] for mn, _ in caixas.values())
    apoio, problemas = {}, []
    for o in objetos:
        vs, ts = malhas[o.name]
        if o.name not in caixas:
            continue
        z0, fundo = area_do_fundo(vs, ts)
        if z0 - mesa < camada / 2:
            apoio[o.name] = 100
            continue
        if fundo <= 0:
            continue
        (ax0, ay0, _), (ax1, ay1, _) = caixas[o.name]
        embaixo = [b for b in objetos if b is not o and b.name in caixas
                   and caixas[b.name][1][2] > z0 - camada + 1e-6
                   and caixas[b.name][0][2] < z0 - camada / 2
                   and caixas[b.name][1][0] > ax0 + 1e-6 and ax1 > caixas[b.name][0][0] + 1e-6
                   and caixas[b.name][1][1] > ay0 + 1e-6 and ay1 > caixas[b.name][0][1] + 1e-6]
        fracao = min(1.0, _area_apoiada(o, embaixo, vs, camada) / fundo)
        apoio[o.name] = round(100 * fracao)
        item = problema_apoio(o.name.split("_")[0], o.name, fracao, z0 - mesa)
        if item:
            problemas.append(item)
    return apoio, problemas


def validar(max_slots=None, limite_mm=None):
    """Mesmas perguntas do passo 1c. Devolve dict com `ok` e as listas `erros` e `avisos`.

    `apoio` diz, por objeto, quanto % do fundo está sobre outro objeto ou na mesa
    (abaixo de 95% é aviso; abaixo de 50%, erro); `base`, a área que adere à mesa.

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

    malhas = {o.name: _malha(o) for o in objetos}
    pontos = [v for vs, _ in malhas.values() for v in vs]
    base = contato_mesa([(None, nome, vs, ts) for nome, (vs, ts) in malhas.items()])
    avisos += [p["msg"] for p in problemas_da_base(base)]
    apoio, sem_apoio = _apoio(objetos, malhas)
    for p in sem_apoio:
        (erros if p["nivel"] == "erro" else avisos).append(p["msg"])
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
            "total_mm": total, "n_slots": len(slots), "interferencias": interferencias,
            "base": base, "apoio": apoio}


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


# --- Base plana: esfera toca a mesa num ponto e descola ------------------------------


def lados_da_secao(verts, tris, z):
    """Conta pura: caixa (x, y) da seção da malha no plano z; (0, 0) se não cruza."""
    xs, ys = [], []
    for t in tris:
        pts = [verts[i] for i in t]
        for p, q in zip(pts, pts[1:] + pts[:1], strict=True):
            if abs(p[2] - z) < 1e-9:  # vértice em cima do plano
                xs.append(p[0])
                ys.append(p[1])
            elif (p[2] - z) * (q[2] - z) < 0:
                f = (z - p[2]) / (q[2] - p[2])
                xs.append(p[0] + f * (q[0] - p[0]))
                ys.append(p[1] + f * (q[1] - p[1]))
    if not xs:
        return 0.0, 0.0
    return max(xs) - min(xs), max(ys) - min(ys)


def corte_para_base(verts, tris, lado_mm=BASE_MIN_MM, precisao=0.05):
    """Conta pura: quanto cortar de baixo para a base ter `lado_mm` × `lado_mm`.

    Sobe de 1 em 1 mm até a seção caber e afina entre os dois últimos planos. Devolve
    o corte em mm (arredondado para cima em `precisao`) ou None se nenhuma seção chega lá.
    """
    zs = [v[2] for v in verts]
    zmin, zmax = min(zs), max(zs)

    def cabe(corte):
        return min(lados_da_secao(verts, tris, zmin + corte)) >= lado_mm

    baixo, alto = 0.0, None
    corte = min(1.0, (zmax - zmin) / 2)
    while corte < zmax - zmin:
        if cabe(corte):
            alto = corte
            break
        baixo, corte = corte, corte + 1.0
    if alto is None:
        return None
    while alto - baixo > precisao:
        meio = (baixo + alto) / 2
        baixo, alto = (baixo, meio) if cabe(meio) else (meio, alto)
    return round(math.ceil(alto / precisao - 1e-9) * precisao, 3)


def aplainar_base(objeto, corte_mm=None, lado_mm=BASE_MIN_MM):
    """Recorta a parte de baixo do objeto com uma booleana, para a peça aderir à mesa.

    `corte_mm` é quanto tirar a partir do ponto mais baixo; None calcula o menor corte
    que deixa a base com `lado_mm` × `lado_mm` (corte_para_base). O cortador é um cubo
    escondido que validar() e exportar() ignoram. Chame depois de estilo(): o que vier
    depois na pilha (Subdivision, Remesh) arredonda a base de novo. Devolve o corte.
    """
    verts, tris = _malha(objeto)
    if corte_mm is None:
        corte_mm = corte_para_base(verts, tris, lado_mm)
        if corte_mm is None:
            raise ValueError(f"{objeto.name}: nenhuma seção chega a {lado_mm} mm; "
                             "apoie a peça num disco do mesmo slot")
    if corte_mm <= 0:
        raise ValueError("corte_mm precisa ser positivo")
    xs, ys, zs = ([v[i] for v in verts] for i in range(3))
    escala = bpy.context.scene.unit_settings.scale_length * 1000
    folga = 1.0
    minimo = (min(xs) - folga, min(ys) - folga, min(zs) - folga)
    maximo = (max(xs) + folga, max(ys) + folga, min(zs) + corte_mm)

    nome = f"corte_{objeto.name}"
    malha = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    lados = [(b - a) / escala for a, b in zip(minimo, maximo, strict=True)]
    bmesh.ops.scale(bm, vec=lados, verts=bm.verts)
    bmesh.ops.translate(bm, vec=[(a + b) / 2 / escala for a, b in zip(minimo, maximo, strict=True)],
                        verts=bm.verts)
    bm.to_mesh(malha)
    bm.free()
    cortador = bpy.data.objects.new(nome, malha)
    cortador[_CORTADOR] = True
    bpy.context.collection.objects.link(cortador)
    cortador.display_type = "WIRE"
    cortador.hide_render = True
    cortador.hide_set(True)

    recorte = objeto.modifiers.new("aplainar", "BOOLEAN")
    recorte.operation = "DIFFERENCE"
    recorte.object = cortador
    bpy.context.view_layer.update()
    return corte_mm


# --- Primitivas: perfil girado em volta de Z (contas puras) + objeto no contrato -----


def arredondar_perfil(pontos, raio, passos=6):
    """Conta pura: troca cada canto interno da linha (r, z) por um arco de `raio`.

    As pontas ficam. O raio encolhe sozinho onde o lado é curto: no máximo metade
    de cada lado que encosta no canto.
    """
    if raio <= 0 or len(pontos) < 3:
        return list(pontos)
    saida = [tuple(pontos[0])]
    for k in range(1, len(pontos) - 1):
        p, a, c = pontos[k], pontos[k - 1], pontos[k + 1]
        la, lc = math.dist(a, p), math.dist(c, p)
        if la == 0 or lc == 0:
            continue
        ua = ((a[0] - p[0]) / la, (a[1] - p[1]) / la)
        uc = ((c[0] - p[0]) / lc, (c[1] - p[1]) / lc)
        angulo = math.acos(max(-1.0, min(1.0, ua[0] * uc[0] + ua[1] * uc[1])))
        if angulo < 1e-6 or angulo > math.pi - 1e-6:
            saida.append(tuple(p))
            continue
        recuo = min(raio / math.tan(angulo / 2), la / 2, lc / 2)
        r = recuo * math.tan(angulo / 2)
        bx, by = ua[0] + uc[0], ua[1] + uc[1]
        nb = math.hypot(bx, by)
        dist = r / math.sin(angulo / 2)
        centro = (p[0] + bx / nb * dist, p[1] + by / nb * dist)
        t1 = (p[0] + ua[0] * recuo, p[1] + ua[1] * recuo)
        t2 = (p[0] + uc[0] * recuo, p[1] + uc[1] * recuo)
        a1 = math.atan2(t1[1] - centro[1], t1[0] - centro[0])
        a2 = math.atan2(t2[1] - centro[1], t2[0] - centro[0])
        giro = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi
        for i in range(passos + 1):
            ang = a1 + giro * i / passos
            saida.append((centro[0] + r * math.cos(ang), centro[1] + r * math.sin(ang)))
    saida.append(tuple(pontos[-1]))
    return saida


def revolucao(perfil, segmentos=32, fechado=False):
    """Conta pura: gira o perfil (r, z) em volta de Z e devolve (verts, faces) fechado.

    Aberto: o perfil sobe por fora do eixo de baixo para cima, começando e terminando
    em r = 0 (viram polos). Fechado: laço anti-horário no plano (r, z), longe do eixo
    (toro). Faces com a normal para fora.
    """
    if segmentos < 3:
        raise ValueError("segmentos precisa ser pelo menos 3")
    pts = []
    for r, z in perfil:
        r = 0.0 if abs(r) < 1e-9 else float(r)
        if not pts or math.dist((r, z), pts[-1]) > 1e-9:
            pts.append((r, float(z)))
    if fechado:
        if len(pts) > 1 and math.dist(pts[0], pts[-1]) <= 1e-9:
            pts.pop()
        aneis = pts
        if len(aneis) < 3 or min(r for r, _ in aneis) <= 0:
            raise ValueError("perfil fechado precisa de 3 pontos, todos fora do eixo")
    else:
        aneis = pts[1:-1]
        if pts[0][0] != 0 or pts[-1][0] != 0:
            raise ValueError("perfil aberto começa e termina no eixo (r = 0)")
        if not aneis or min(r for r, _ in aneis) <= 0:
            raise ValueError("perfil aberto precisa de pontos fora do eixo entre os polos")

    angulos = [2 * math.pi * i / segmentos for i in range(segmentos)]
    verts = [] if fechado else [(0.0, 0.0, pts[0][1])]
    inicio = len(verts)
    for r, z in aneis:
        verts += [(r * math.cos(a), r * math.sin(a), z) for a in angulos]

    def v(k, i):
        return inicio + k * segmentos + i % segmentos

    n = len(aneis)
    faces = []
    for k in range(n if fechado else n - 1):
        k2 = (k + 1) % n
        faces += [(v(k, i), v(k, i + 1), v(k2, i + 1), v(k2, i)) for i in range(segmentos)]
    if not fechado:
        topo = len(verts)
        verts.append((0.0, 0.0, pts[-1][1]))
        faces += [(0, v(0, i + 1), v(0, i)) for i in range(segmentos)]
        faces += [(topo, v(n - 1, i), v(n - 1, i + 1)) for i in range(segmentos)]
    return verts, faces


def perfil_capsula(raio, altura, aneis=8):
    """Conta pura: perfil da cápsula em pé, centrada em z = 0, `altura` de ponta a ponta."""
    if raio <= 0 or altura < 2 * raio:
        raise ValueError("cápsula precisa de raio positivo e altura de pelo menos 2 × raio")
    meio = altura / 2 - raio
    baixo = [(raio * math.cos(f), -meio + raio * math.sin(f))
             for f in (-math.pi / 2 + math.pi / 2 * k / aneis for k in range(aneis + 1))]
    cima = [(raio * math.cos(f), meio + raio * math.sin(f))
            for f in (math.pi / 2 * k / aneis for k in range(aneis + 1))]
    return [(0.0, -altura / 2)] + baixo[1:] + cima[:-1] + [(0.0, altura / 2)]


def perfil_cone(raio_base, raio_topo, altura, raio_borda=1.0, passos=6):
    """Conta pura: tronco de cone centrado em z = 0, com as bordas arredondadas.

    `raio_topo` 0 dá cone de ponta (a ponta não arredonda).
    """
    if raio_base <= 0 or raio_topo < 0 or altura <= 0:
        raise ValueError("cone precisa de raio_base e altura positivos e raio_topo >= 0")
    h = altura / 2
    cantos = [(0.0, -h), (raio_base, -h), (raio_topo, h)]
    if raio_topo > 0:
        cantos.append((0.0, h))
    return arredondar_perfil(cantos, raio_borda, passos)


def perfil_toro(raio_maior, raio_menor, aneis=16):
    """Conta pura: círculo do tubo, anti-horário, para revolucao(fechado=True)."""
    if not 0 < raio_menor < raio_maior:
        raise ValueError("toro precisa de 0 < raio_menor < raio_maior")
    return [(raio_maior + raio_menor * math.cos(2 * math.pi * k / aneis),
             raio_menor * math.sin(2 * math.pi * k / aneis)) for k in range(aneis)]


def _objeto(nome, verts, faces, centro, cor):
    """Objeto no contrato a partir de verts em mm, com a origem no zero do mundo."""
    escala = bpy.context.scene.unit_settings.scale_length * 1000
    cx, cy, cz = centro
    malha = bpy.data.meshes.new(nome)
    malha.from_pydata([((x + cx) / escala, (y + cy) / escala, (z + cz) / escala)
                       for x, y, z in verts], [], faces)
    malha.validate()
    malha.update()
    objeto = bpy.data.objects.new(nome, malha)
    bpy.context.collection.objects.link(objeto)
    colorir(objeto, cor)
    return objeto


def esfera(nome, raio, centro, cor, escala=(1, 1, 1), sub=3):
    """Icosfera; `sub` baixo dá o visual low-poly. Toca a mesa num ponto: aplainar_base."""
    from mathutils import Matrix

    malha = bpy.data.meshes.new(nome)
    bm = bmesh.new()
    matriz = Matrix.Translation(centro) @ Matrix.Diagonal((*escala, 1))
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=raio, matrix=matriz)
    bm.to_mesh(malha)
    bm.free()
    objeto = bpy.data.objects.new(nome, malha)
    bpy.context.collection.objects.link(objeto)
    colorir(objeto, cor)
    return objeto


def capsula(nome, raio, altura, centro, cor, segmentos=32, aneis=8):
    """Cápsula em pé (eixo Z): cilindro com meia esfera em cada ponta."""
    return _objeto(nome, *revolucao(perfil_capsula(raio, altura, aneis), segmentos),
                   centro, cor)


def cone_arredondado(nome, raio_base, raio_topo, altura, centro, cor, raio_borda=1.0,
                     segmentos=48):
    """Tronco de cone em pé com as bordas arredondadas; base plana em baixo."""
    perfil = perfil_cone(raio_base, raio_topo, altura, raio_borda)
    return _objeto(nome, *revolucao(perfil, segmentos), centro, cor)


def toro(nome, raio_maior, raio_menor, centro, cor, segmentos=48, aneis=16):
    """Toro deitado (eixo Z). Encosta na mesa só numa faixa fina: aplainar_base."""
    perfil = perfil_toro(raio_maior, raio_menor, aneis)
    return _objeto(nome, *revolucao(perfil, segmentos, fechado=True), centro, cor)


def caixa_arredondada(nome, tamanho, centro, cor, raio=1.0, segmentos=3):
    """Cubo com as arestas arredondadas por um modificador Bevel (o raio é a largura)."""
    sx, sy, sz = tamanho
    if min(tamanho) <= 0:
        raise ValueError("tamanho precisa ser positivo nos três eixos")
    cx, cy, cz = centro
    vs = [(x * sx / 2, y * sy / 2, z * sz / 2)
          for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4),
             (1, 5, 7, 3)]
    objeto = _objeto(nome, vs, faces, (cx, cy, cz), cor)
    if raio > 0:
        escala = bpy.context.scene.unit_settings.scale_length * 1000
        bisel = objeto.modifiers.new("arredondar", "BEVEL")
        bisel.width = min(raio, min(tamanho) / 2 - 1e-3) / escala
        bisel.segments = segmentos
        bisel.limit_method = "NONE"
        bpy.context.view_layer.update()
    return objeto


def espelhar(objeto, eixo="X"):
    """Modificador Mirror no plano do eixo, pela origem do objeto (o zero do mundo).

    Corta (bisect) o que passa do plano e solda a emenda: modele a metade que interessa,
    atravessando o plano ou longe dele. Fica a metade do lado onde está a maior parte.
    """
    indice = "XYZ".index(eixo.upper())
    coords = [v.co[indice] for v in objeto.data.vertices]
    espelho = objeto.modifiers.new("espelhar", "MIRROR")
    espelho.use_axis = [i == indice for i in range(3)]
    espelho.use_bisect_axis = [i == indice for i in range(3)]
    negativo = bool(coords) and sum(coords) / len(coords) < 0
    espelho.use_bisect_flip_axis = [i == indice and negativo for i in range(3)]
    espelho.use_mirror_merge = True
    espelho.merge_threshold = 0.01 / (bpy.context.scene.unit_settings.scale_length * 1000)
    bpy.context.view_layer.update()
    return espelho


# --- Estilos prontos: modificadores na ordem certa ----------------------------------

ESTILOS = ("low-poly", "liso", "facetado")


def parametros_estilo(estilo, maior_mm):
    """Conta pura: modificadores (tipo, propriedades) e sombreamento de cada estilo.

    - low-poly: Decimate planar junta faces quase no mesmo plano; facetas grandes.
    - liso (chibi): Subdivision 2 arredonda, Remesh voxel funde as cascas do objeto
      numa malha só (voxel cresce com a peça, nunca abaixo de 0,25 mm).
    - facetado: Decimate por colapso deixa poucos triângulos irregulares, de pedra.
    """
    if estilo == "low-poly":
        mods = [("DECIMATE", {"decimate_type": "DISSOLVE", "angle_limit": math.radians(15)})]
        return {"modificadores": mods, "liso": False}
    if estilo == "liso":
        voxel = round(max(0.25, maior_mm / 200), 3)
        mods = [("SUBSURF", {"levels": 2, "render_levels": 2}),
                ("REMESH", {"mode": "VOXEL", "voxel_size": voxel, "adaptivity": 0.0})]
        return {"modificadores": mods, "liso": True, "voxel_mm": voxel}
    if estilo == "facetado":
        mods = [("DECIMATE", {"decimate_type": "COLLAPSE", "ratio": 0.15,
                              "use_collapse_triangulate": True})]
        return {"modificadores": mods, "liso": False}
    raise ValueError(f"estilo {estilo!r}: use um de {', '.join(ESTILOS)}")


def estilo(objeto, nome):
    """Aplica um estilo pronto (ESTILOS) como modificadores no fim da pilha."""
    verts = _malha(objeto)[0]
    maior = max(max(v[i] for v in verts) - min(v[i] for v in verts) for i in range(3))
    params = parametros_estilo(nome, maior)
    escala = bpy.context.scene.unit_settings.scale_length * 1000
    for tipo, props in params["modificadores"]:
        mod = objeto.modifiers.new(f"{nome}_{tipo.lower()}", tipo)
        for chave, valor in props.items():
            setattr(mod, chave, valor / escala if chave == "voxel_size" else valor)
    for face in objeto.data.polygons:
        face.use_smooth = params["liso"]
    bpy.context.view_layer.update()
    return params
