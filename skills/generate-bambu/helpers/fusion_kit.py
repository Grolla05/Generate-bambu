"""Peças comuns aos modelos de `modelos/`: um conserto aqui vale para todos.

Por que existe: `colorir()` estava copiado nos 5 modelos e `texto_que_cabe()` em 3.
Toda melhoria de acabamento (texto, chanfro, borda) teria de ser feita cinco vezes
e podia divergir. Os modelos ficam só com parâmetros e composição.

Roda DENTRO do Fusion. O modelo importa este arquivo pela pasta da skill, como o
passo 3 importa `agrupar_3mf.py`, com `importlib.reload` (o Python do Fusion
continua vivo depois que o plugin atualiza). Último recurso: colar o arquivo
inteiro no começo do script.

As funções puras (sem `adsk`) também rodam fora do Fusion, para os testes.
"""

import re

try:
    import adsk.core
    import adsk.fusion
except ImportError:          # fora do Fusion: só as funções puras servem
    adsk = None

CAMADA = 0.12
APARENCIA_BASE = ('Fusion Appearance Library', 'Paint - Enamel Glossy (Yellow)')
_RE_HEX = re.compile(r'^#[0-9a-fA-F]{6}$')


# --- funções puras ----------------------------------------------------------

def cm(mm):
    """A API do Fusion mede em centímetro; os modelos, em milímetro."""
    return mm / 10.0


def hex_para_rgb(hexcor):
    """'#1f4e9c' -> (31, 78, 156). Recusa o que não for #rrggbb."""
    if not isinstance(hexcor, str) or not _RE_HEX.match(hexcor):
        raise ValueError(f'cor {hexcor!r} fora do padrão #rrggbb')
    return tuple(int(hexcor[i:i + 2], 16) for i in (1, 3, 5))


def nome_da_cor(hexcor):
    """Nome da appearance no contrato `cor_#rrggbb` (minúsculo)."""
    hex_para_rgb(hexcor)
    return 'cor_' + hexcor.lower()


# --- funções do Fusion ------------------------------------------------------

def documento_novo():
    """Documento novo, paramétrico, em mm. Devolve (app, des, root)."""
    app = adsk.core.Application.get()
    app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    des = adsk.fusion.Design.cast(app.activeProduct)
    des.designType = adsk.fusion.DesignTypes.ParametricDesignType
    des.fusionUnitsManager.distanceDisplayUnits = \
        adsk.fusion.DistanceUnits.MillimeterDistanceUnits
    return app, des, des.rootComponent


def colorir(body, hexcor):
    """Uma appearance `cor_#rrggbb` por cor, criada uma vez e reaproveitada."""
    des = adsk.fusion.Design.cast(body.parentComponent.parentDesign)
    nome = nome_da_cor(hexcor)
    a = des.appearances.itemByName(nome)
    if not a:
        app = adsk.core.Application.get()
        biblioteca, aparencia = APARENCIA_BASE
        modelo = app.materialLibraries.itemByName(biblioteca).appearances.itemByName(aparencia)
        a = des.appearances.addByCopy(modelo, nome)
        r, g, b = hex_para_rgb(hexcor)
        for p in a.appearanceProperties:
            if isinstance(p, adsk.core.ColorProperty) and \
               p.id in ('opaque_albedo', 'generic_diffuse'):
                p.value = adsk.core.Color.create(r, g, b, 255)
    body.appearance = a


def plano_em(root, expressao):
    """Plano de construção paralelo ao XY, à altura `expressao` ('base', '3 mm'...)."""
    pi = root.constructionPlanes.createInput()
    pi.setByOffset(root.xYConstructionPlane, adsk.core.ValueInput.createByString(expressao))
    return root.constructionPlanes.add(pi)


def perfil_por_area(sk, maior=True):
    """Perfil de maior (ou menor) área do sketch: placa com furo, anel entre dois contornos."""
    perfis = (sk.profiles.item(i) for i in range(sk.profiles.count))
    escolha = max if maior else min
    return escolha(perfis, key=lambda p: p.areaProperties().area)


def arestas_verticais(body):
    """Arestas retas verticais: mesmo x e y, z diferente.

    Sem a condição do z, a borda circular de um furo (início == fim) entra junto
    e o fillet falha.
    """
    arestas = adsk.core.ObjectCollection.create()
    for ed in body.edges:
        s, t = ed.startVertex.geometry, ed.endVertex.geometry
        if abs(s.x - t.x) < 1e-6 and abs(s.y - t.y) < 1e-6 and abs(s.z - t.z) > 1e-6:
            arestas.add(ed)
    return arestas


def texto_que_cabe(sk, texto, x0, x1, alt_max, fonte):
    """Texto centrado entre x0 e x1 (mm); encolhe até caber. Devolve (texto, altura).

    A caixa do `setAsMultiLine` não limita a largura: o texto transborda dela,
    então a largura é medida na bounding box e a fonte encolhe até caber.
    """
    P = adsk.core.Point3D.create
    alt = alt_max
    for _ in range(8):
        ti = sk.sketchTexts.createInput2(texto, cm(alt))
        ti.setAsMultiLine(P(cm(x0), cm(-alt_max / 2), 0), P(cm(x1), cm(alt_max / 2), 0),
                          adsk.core.HorizontalAlignments.CenterHorizontalAlignment,
                          adsk.core.VerticalAlignments.MiddleVerticalAlignment, 0)
        ti.fontName = fonte
        st = sk.sketchTexts.add(ti)
        bb = st.boundingBox
        larg = (bb.maxPoint.x - bb.minPoint.x) * 10
        if larg <= (x1 - x0) + 1e-3:
            return st, alt
        st.deleteMe()
        alt *= (x1 - x0) / larg * 0.97
    raise RuntimeError('texto não coube depois de 8 tentativas')
