"""Transforma slots de malha num projeto nativo do Bambu Studio.

Um 3MF padrão só vira peça multicor pelos diálogos da interface. Este projeto já nasce
como o Bambu Studio salva: um objeto pai com uma parte por slot, com `extruder` em
`model_settings.config` e a configuração em `project_settings.config`. Assim o CLI fatia
sem soltar o relevo da base e a interface abre sem diálogo nenhum.

Stdlib pura.
"""

import json
import math
import uuid
import zipfile
from xml.sax.saxutils import quoteattr

import miniatura

MARGEM_MM = 3.0
# A torre de purga mora no canto de cima à esquerda: x até 60 e do y dela até o fim da mesa.
TORRE_X_MM = 60.0
FOLGA_TORRE_MM = 5.0
# Espaço entre cópias do lote: o bico passa entre elas sem arrastar a vizinha.
ESPACO_COPIAS_MM = 5.0

_NS = (
    'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
    'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
    'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" '
    'requiredextensions="p"'
)
_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model" '
    'ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
    '<Default Extension="png" ContentType="image/png"/></Types>'
)
_RELS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Target="{}" Id="rel-1" '
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
)
_OBJETOS = "/3D/Objects/object_1.model"
# Raiz do pacote: modelo + miniaturas (padrão OPC e as capas que o Bambu Studio lê).
_RELS_RAIZ = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Target="/3D/3dmodel.model" Id="rel-1" '
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
    '<Relationship Target="/Metadata/plate_1.png" Id="rel-2" '
    'Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail"/>'
    '<Relationship Target="/Metadata/plate_1.png" Id="rel-4" '
    'Type="http://schemas.bambulab.com/package/2021/cover-thumbnail-middle"/>'
    '<Relationship Target="/Metadata/plate_1_small.png" Id="rel-5" '
    'Type="http://schemas.bambulab.com/package/2021/cover-thumbnail-small"/>'
    '</Relationships>'
)


class ErroPeca(ValueError):
    """A peça não cabe na mesa do jeito que o fatiamento precisa."""


def caixa(slots):
    """(xmin, ymin, zmin, xmax, ymax, zmax) de todos os slots juntos."""
    pontos = [v for s in slots for v in s["verts"]]
    if not pontos:
        raise ErroPeca("nenhuma malha para fatiar")
    x, y, z = zip(*pontos, strict=True)
    return min(x), min(y), min(z), max(x), max(y), max(z)


def maior_lado_multicor(mesa_mm):
    """Maior lado de peça multicor que ainda deixa a torre de purga caber."""
    return mesa_mm - TORRE_X_MM - MARGEM_MM


def posicionar(largura, profundidade, n_slots, y_torre, mesa_mm=256):
    """(x0, y0) do canto da peça na mesa, ou None se não sobrar lugar para a torre.

    Centra sempre que der. Multicor que invade a torre anda o mínimo para sair dela.
    """
    x0, y0 = (mesa_mm - largura) / 2, (mesa_mm - profundidade) / 2
    limite_y = y_torre - FOLGA_TORRE_MM
    if n_slots == 1 or x0 >= TORRE_X_MM or y0 + profundidade <= limite_y:
        return x0, y0
    opcoes = []
    if largura <= maior_lado_multicor(mesa_mm):
        opcoes.append((TORRE_X_MM - x0, TORRE_X_MM, y0))
    if limite_y - profundidade >= MARGEM_MM:
        opcoes.append((y0 + profundidade - limite_y, x0, limite_y - profundidade))
    if not opcoes:
        return None
    _, x, y = min(opcoes)
    return x, y


def _invade_torre(x0, y0, profundidade, n_slots, y_torre):
    return n_slots > 1 and x0 < TORRE_X_MM and y0 + profundidade > y_torre - FOLGA_TORRE_MM


def _celulas(x0, y0, colunas, linhas, largura, profundidade, espaco):
    passo_x, passo_y = largura + espaco, profundidade + espaco
    return [(x0 + c * passo_x, y0 + r * passo_y) for r in range(linhas) for c in range(colunas)]


def grade(largura, profundidade, n, n_slots, y_torre, mesa_mm=256, espaco_mm=ESPACO_COPIAS_MM):
    """Posições (x0, y0) de até `n` cópias na mesa e quantas cabem no máximo.

    Uma cópia é o `posicionar()` de sempre. Várias viram um bloco em grade o mais quadrado
    possível, centrado e deslocado como uma peça só para sair da torre. Se o bloco não
    couber, a grade ocupa a mesa toda (multicor encostada à direita), sem as células que
    caem na torre de purga.
    """
    if n <= 1:
        posicao = posicionar(largura, profundidade, n_slots, y_torre, mesa_mm)
        return ([posicao], 1) if posicao else ([], 0)
    util = mesa_mm - 2 * MARGEM_MM
    max_col = int((util + espaco_mm) // (largura + espaco_mm))
    max_lin = int((util + espaco_mm) // (profundidade + espaco_mm))
    if max_col < 1 or max_lin < 1:
        return [], 0

    largura_toda = max_col * largura + (max_col - 1) * espaco_mm
    # Uma cor centra; multicor encosta à direita para sobrar o canto da torre.
    x_inicio = (mesa_mm - largura_toda) / 2 if n_slots == 1 else mesa_mm - MARGEM_MM - largura_toda
    todas = [
        p for p in _celulas(x_inicio, MARGEM_MM, max_col, max_lin,
                            largura, profundidade, espaco_mm)
        if not _invade_torre(p[0], p[1], profundidade, n_slots, y_torre)
    ]
    cabem = len(todas)

    colunas = min(max_col, math.ceil(math.sqrt(n * profundidade / largura)))
    colunas = max(colunas, math.ceil(n / max_lin))
    linhas = math.ceil(n / colunas)
    if colunas <= max_col and linhas <= max_lin:
        bloco_l = colunas * largura + (colunas - 1) * espaco_mm
        bloco_p = linhas * profundidade + (linhas - 1) * espaco_mm
        canto = posicionar(bloco_l, bloco_p, n_slots, y_torre, mesa_mm)
        if canto:
            celulas = _celulas(*canto, colunas, linhas, largura, profundidade, espaco_mm)
            return celulas[:n], max(cabem, n)
    return todas[:n], cabem


def _modelo_objetos(slots, dx, dy, dz):
    linhas = [
        f'<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" {_NS}>',
        ' <metadata name="BambuStudio:3mfVersion">1</metadata>',
        " <resources>",
    ]
    for i, s in enumerate(slots, 1):
        linhas.append(f'  <object id="{i}" p:UUID="{uuid.uuid4()}" type="model"><mesh><vertices>')
        linhas += [f'<vertex x="{x + dx:.6f}" y="{y + dy:.6f}" z="{z + dz:.6f}"/>'
                   for x, y, z in s["verts"]]
        linhas.append("</vertices><triangles>")
        linhas += [f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in s["tris"]]
        linhas.append("</triangles></mesh></object>")
    linhas += [" </resources>", " <build/>", "</model>"]
    return "\n".join(linhas)


def _modelo_raiz(n, pai, centros, versao):
    componentes = "".join(
        f'<component p:path="{_OBJETOS}" objectid="{i}" p:UUID="{uuid.uuid4()}" '
        'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>'
        for i in range(1, n + 1)
    )
    # Uma cópia do lote = um item a mais apontando para o mesmo objeto pai.
    itens = "".join(
        f'<item objectid="{pai}" p:UUID="{uuid.uuid4()}" '
        f'transform="1 0 0 0 1 0 0 0 1 {x:.6f} {y:.6f} 0" printable="1"/>'
        for x, y in centros
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<model unit="millimeter" xml:lang="en-US" {_NS}>\n'
        f' <metadata name="Application">BambuStudio-{versao}</metadata>\n'
        ' <metadata name="BambuStudio:3mfVersion">1</metadata>\n'
        f' <resources><object id="{pai}" p:UUID="{uuid.uuid4()}" type="model">'
        f"<components>{componentes}</components></object></resources>\n"
        f' <build p:UUID="{uuid.uuid4()}">{itens}</build>\n</model>'
    )


def _model_settings(slots, pai, nome, copias=1, extrusores=None):
    extrusores = extrusores or list(range(1, len(slots) + 1))
    partes = []
    for i, (s, extrusor) in enumerate(zip(slots, extrusores, strict=True), 1):
        partes.append(
            f'    <part id="{i}" subtype="normal_part" uuid="{uuid.uuid4()}">\n'
            f'      <metadata key="name" value={quoteattr(s["slot"])}/>\n'
            '      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
            f'      <metadata key="extruder" value="{extrusor}"/>\n'
            f'      <mesh_stat face_count="{len(s["tris"])}" edges_fixed="0" '
            'degenerate_facets="0" facets_removed="0" facets_reversed="0" '
            'backwards_edges="0"/>\n    </part>'
        )
    # Uma cópia do lote = uma instância a mais do mesmo objeto na placa.
    instancias = "".join(
        f'    <model_instance>\n      <metadata key="object_id" value="{pai}"/>\n'
        f'      <metadata key="instance_id" value="{i}"/>\n'
        f'      <metadata key="identify_id" value="{i + 1}"/>\n'
        "    </model_instance>\n"
        for i in range(copias)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n'
        f'  <object id="{pai}">\n    <metadata key="name" value={quoteattr(nome)}/>\n'
        '    <metadata key="extruder" value="1"/>\n' + "\n".join(partes) + "\n  </object>\n"
        '  <plate>\n    <metadata key="plater_id" value="1"/>\n'
        '    <metadata key="plater_name" value=""/>\n'
        '    <metadata key="locked" value="false"/>\n'
        '    <metadata key="thumbnail_file" value="Metadata/plate_1.png"/>\n'
        + instancias + "  </plate>\n</config>"
    )


def gravar_projeto(slots, saida, configuracao, nome, versao, posicao, extrusores=None):
    """Grava o projeto com a base em z = 0.

    `posicao` é o canto (x0, y0) de uma peça ou uma lista deles, uma por cópia do lote.
    `extrusores` diz o filamento (1-based) de cada slot; padrão: slot i no filamento i.
    Com o mapa do AMS, o filamento é a bandeja onde o carretel está.
    """
    posicoes = [posicao] if isinstance(posicao[0], (int, float)) else list(posicao)
    xmin, ymin, zmin, xmax, ymax, _ = caixa(slots)
    cx, cy = (xmin + xmax) / 2, (ymin + ymax) / 2
    n, pai = len(slots), len(slots) + 1
    centros = [(x0 + (xmax - xmin) / 2, y0 + (ymax - ymin) / 2) for x0, y0 in posicoes]
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("_rels/.rels", _RELS_RAIZ)
        z.writestr("3D/3dmodel.model", _modelo_raiz(n, pai, centros, versao))
        z.writestr("3D/_rels/3dmodel.model.rels", _RELS.format(_OBJETOS))
        z.writestr(_OBJETOS.lstrip("/"), _modelo_objetos(slots, -cx, -cy, -zmin))
        z.writestr("Metadata/model_settings.config",
                   _model_settings(slots, pai, nome, len(centros), extrusores))
        z.writestr("Metadata/project_settings.config", json.dumps(configuracao, indent=1))
        for caminho, dados in miniatura.arquivos(slots).items():
            z.writestr(caminho, dados)
