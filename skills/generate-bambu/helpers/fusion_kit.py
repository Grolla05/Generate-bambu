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
CHANFRO_BASE = 0.5   # aresta de baixo: tira o pé de elefante (fdm-a1.md: 0,5 a 1 mm)
CHANFRO_MAX = 1.0
# traço fino some no slicer; mesmos limites de agrupar_3mf (o teste cobra)
PAREDE_AVISO_MM = 0.8
PAREDE_ERRO_MM = 0.4
# traço (perna da letra) / altura nominal da fonte, aproximado (Arial Black 12-18%,
# Arial 8-10%); fonte fora da tabela usa o menor valor, para errar do lado do aviso
TRACO_FONTE = {
    'Arial Black': 0.15,
    'Impact': 0.13,
    'Verdana': 0.10,
    'Tahoma': 0.10,
    'Arial': 0.09,
    'Calibri': 0.08,
}
PROP_TEXTO = 0.6     # altura nominal da letra <= 60% da altura livre: sempre sobra respiro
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


def fator_texto(larg, alt, livre_l, livre_a):
    """Escala que faz o texto caber nos dois eixos: < 1 encolhe, >= 1 já cabe.

    Mede a altura REAL (acento e descendente passam da altura nominal da fonte),
    não só a largura.
    """
    if larg <= 0 or alt <= 0:
        raise ValueError(f'texto sem tamanho: {larg} x {alt} mm')
    return min(livre_l / larg, livre_a / alt)


def folgas_texto(bbox, area):
    """Sobra do texto até cada lado da área livre, em mm: (esquerda, baixo, direita, cima).

    `bbox` e `area` são (x0, y0, x1, y1). Valor negativo = texto passou da área.
    """
    return (bbox[0] - area[0], bbox[1] - area[1], area[2] - bbox[2], area[3] - bbox[3])


def checar_chanfro(mm, espessura_mm=None):
    """Chanfro da aresta de baixo em mm: 0 desliga; até CHANFRO_MAX e abaixo da espessura."""
    if mm < 0 or mm > CHANFRO_MAX:
        raise ValueError(f'chanfro de base {mm} mm fora de 0 a {CHANFRO_MAX} mm')
    if espessura_mm is not None and mm and mm >= espessura_mm / 2:
        raise ValueError(f'chanfro de {mm} mm come metade da espessura de {espessura_mm} mm')
    return mm


def traco_estimado(fonte, altura_mm):
    """Espessura aproximada da perna da letra em mm: altura × proporção da fonte."""
    return altura_mm * TRACO_FONTE.get(fonte, min(TRACO_FONTE.values()))


def aviso_traco(fonte, altura_mm):
    """Texto do aviso quando o traço estimado fica abaixo de PAREDE_AVISO_MM, ou None."""
    traco = traco_estimado(fonte, altura_mm)
    if traco >= PAREDE_AVISO_MM:
        return None
    fora = '' if fonte in TRACO_FONTE else ' (fonte fora da tabela, estimativa por baixo)'
    efeito = 'não sai' if traco < PAREDE_ERRO_MM else 'pode sumir no slicer'
    return (f'{fonte} a {altura_mm:.1f} mm tem traço de ~{traco:.2f} mm{fora}: {efeito}; '
            'aumente o texto ou use fonte mais grossa (Arial Black)')


def nome_da_cor(hexcor):
    """Nome da appearance no contrato `cor_#rrggbb` (minúsculo)."""
    hex_para_rgb(hexcor)
    return 'cor_' + hexcor.lower()


# acabamento das arestas de cima (A1): aresta viva corta a mão, lasca e marca as camadas
ACABAMENTOS = ('fillet', 'chanfro', 'nenhum')
ACABAMENTO_TOPO = 'fillet'
ACABAMENTO_MM = 0.8   # fillet 0,5 a 1 mm; chanfro 0,4 a 0,6 mm
ACABAMENTO_MAX = 1.5


def checar_acabamento(modo, mm, margem_mm=None, espessura_mm=None):
    """Tamanho efetivo do acabamento de topo em mm (0 = nada a fazer).

    `modo` é 'fillet', 'chanfro' ou 'nenhum'; 'nenhum' ou `mm = 0` desligam.
    `margem_mm` é a distância da beira do topo até o relevo mais próximo (RECUO,
    MARGEM): o acabamento ocupa `mm` dessa faixa, então precisa ser MENOR que ela,
    senão o relevo fica pendurado sobre a curva. `espessura_mm` é a medida mais fina
    que o acabamento come (altura da placa, parede da caixa): como `checar_chanfro`,
    recusa comer metade dela.
    """
    if modo not in ACABAMENTOS:
        raise ValueError(f'ACABAMENTO_TOPO {modo!r}: use um de {", ".join(ACABAMENTOS)}')
    if modo == 'nenhum' or mm == 0:
        return 0
    if mm < 0 or mm > ACABAMENTO_MAX:
        raise ValueError(f'{modo} de topo {mm} mm fora de 0 a {ACABAMENTO_MAX} mm')
    if margem_mm is not None and mm >= margem_mm:
        raise ValueError(f'{modo} de topo de {mm} mm não cabe na margem de {margem_mm} mm até '
                         'o relevo: o relevo ficaria pendurado sobre a curva; diminua '
                         'ACABAMENTO_MM ou aumente a margem (RECUO/MARGEM)')
    if espessura_mm is not None and mm >= espessura_mm / 2:
        raise ValueError(f'{modo} de topo de {mm} mm come metade da espessura de '
                         f'{espessura_mm} mm')
    return mm


# conferência visual (1d): de onde a câmera olha, nas coordenadas do MODELO (z = altura
# da peça), e qual eixo aponta para cima na imagem; não depende de o Fusion estar em
# Y ou Z para cima, ao contrário das vistas com nome do screenshot
VISTAS = {
    'cima': ((0, 0, 1), (0, 1, 0)),
    'baixo': ((0, 0, -1), (0, 1, 0)),
    'frente': ((0, -1, 0), (0, 0, 1)),
    'lado': ((1, 0, 0), (0, 0, 1)),
    'iso': ((1, -1, 1), (0, 0, 1)),
}


def juntar_caixas(caixas):
    """Caixa que contém todas: cada uma é (x0, y0, z0, x1, y1, z1)."""
    caixas = list(caixas)
    if not caixas:
        raise ValueError('nenhuma caixa para juntar')
    return tuple(min(c[i] for c in caixas) for i in range(3)) + \
        tuple(max(c[i] for c in caixas) for i in range(3, 6))


def _unit(v):
    norma = sum(x * x for x in v) ** 0.5
    if not norma:
        raise ValueError('vista sem direção')
    return [x / norma for x in v]


def _escalar(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cruz(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def camera_na_caixa(caixa, vista='cima', margem=1.2, aspecto=1.6):
    """Câmera ortográfica enquadrada em `caixa` = (x0, y0, z0, x1, y1, z1), qualquer unidade.

    Devolve dict(alvo, olho, cima, largura, altura): o alvo é o centro da caixa; o olho
    fica na direção de `vista` (nome de VISTAS ou vetor (x, y, z)); largura e altura
    são o recorte visível (`Camera.setExtents`), com a caixa projetada na tela mais
    `margem` de respiro (1,2 = 20%), na proporção `aspecto` do screenshot (800/500).
    """
    if margem < 1:
        raise ValueError(f'margem {margem} < 1 corta o detalhe na imagem')
    direcao, cima = VISTAS[vista] if isinstance(vista, str) else (vista, (0, 0, 1))
    d = _unit(direcao)
    if abs(_escalar(d, cima)) > 0.99:   # olhando ao longo do "cima"
        cima = (0, 1, 0) if abs(d[1]) < 0.99 else (1, 0, 0)
    direita = _unit(_cruz([-v for v in d], cima))
    cima = _unit(_cruz(direita, [-v for v in d]))
    cantos = [(x, y, z) for x in (caixa[0], caixa[3]) for y in (caixa[1], caixa[4])
              for z in (caixa[2], caixa[5])]

    def faixa(eixo):
        p = [_escalar(c, eixo) for c in cantos]
        return max(p) - min(p)

    alvo = tuple((caixa[i] + caixa[i + 3]) / 2 for i in range(3))
    altura = max(faixa(cima), faixa(direita) / aspecto, 1e-3) * margem
    raio = sum((caixa[i + 3] - caixa[i]) ** 2 for i in range(3)) ** 0.5 + altura
    olho = tuple(alvo[i] + d[i] * raio * 2 for i in range(3))
    return dict(alvo=alvo, olho=olho, cima=tuple(cima), largura=altura * aspecto,
                altura=altura)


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


def arestas_de_baixo(body):
    """Arestas inteiras no plano da mesa (z = 0): contorno de fora e de furo."""
    arestas = adsk.core.ObjectCollection.create()
    for ed in body.edges:
        bb = ed.boundingBox
        if abs(bb.minPoint.z) < 1e-6 and abs(bb.maxPoint.z) < 1e-6:
            arestas.add(ed)
    return arestas


def chanfro_base(body, mm=CHANFRO_BASE, espessura_mm=None):
    """Chanfra a aresta de baixo de `body` (a primeira camada sai esmagada e larga).

    Chame logo depois de criar a base e dos fillets verticais, antes das camadas
    de cor. Em caixa com shell, depois do shell (só o contorno de fora fica em z = 0).
    `mm = 0` não faz nada. Devolve a feature (ou None).
    """
    if not checar_chanfro(mm, espessura_mm):
        return None
    arestas = arestas_de_baixo(body)
    if arestas.count == 0:
        raise RuntimeError(f'{body.name}: nenhuma aresta em z = 0, o corpo não toca a mesa')
    feats = body.parentComponent.features.chamferFeatures
    ci = feats.createInput2()
    ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(
        arestas, adsk.core.ValueInput.createByString(f'{mm} mm'), True)
    return feats.add(ci)


def arestas_do_topo(body):
    """Arestas inteiras no plano de cima do corpo (z máximo): contorno, furo e rasgo."""
    z = body.boundingBox.maxPoint.z
    arestas = adsk.core.ObjectCollection.create()
    for ed in body.edges:
        bb = ed.boundingBox
        if abs(bb.minPoint.z - z) < 1e-6 and abs(bb.maxPoint.z - z) < 1e-6:
            arestas.add(ed)
    return arestas


def acabamento_topo(body, modo=ACABAMENTO_TOPO, mm=ACABAMENTO_MM, margem_mm=None,
                    espessura_mm=None):
    """Fillet ou chanfro nas arestas do topo de `body` (aresta viva corta e lasca).

    Chame depois do fillet vertical, do shell e de `chanfro_base`, e ANTES de
    qualquer relevo ou camada de cor por cima: depois, o relevo pode ficar
    pendurado sobre a curva. `margem_mm` é a distância da beira até o relevo e
    `espessura_mm`, a medida mais fina comida (ver `checar_acabamento`). 'nenhum' ou
    `mm = 0` não fazem nada. Devolve a feature (ou None).
    """
    mm = checar_acabamento(modo, mm, margem_mm, espessura_mm)
    if not mm:
        return None
    arestas = arestas_do_topo(body)
    if arestas.count == 0:
        raise RuntimeError(f'{body.name}: nenhuma aresta no topo para o acabamento')
    feats = body.parentComponent.features
    valor = adsk.core.ValueInput.createByString(f'{mm} mm')
    if modo == 'fillet':
        fi = feats.filletFeatures.createInput()
        fi.edgeSetInputs.addConstantRadiusEdgeSet(arestas, valor, True)
        return feats.filletFeatures.add(fi)
    ci = feats.chamferFeatures.createInput2()
    ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(arestas, valor, True)
    return feats.chamferFeatures.add(ci)


def texto_que_cabe(sk, texto, area, fonte, prop_max=PROP_TEXTO):
    """Texto dentro de `area` = (x0, y0, x1, y1) em mm, centrado pela forma real.

    Começa com a letra em `prop_max` da altura livre e encolhe até a bounding box
    caber nos DOIS eixos (acento e descendente contam). Depois desloca o texto
    pela diferença entre o centro da bounding box e o centro da área, para ficar
    centrado no olho, e não pela linha de base da fonte. Sempre uma linha só: a
    caixa do `setAsMultiLine` é larga para o Fusion não quebrar no espaço, e não
    limita nada; tudo é medido na bounding box.

    Devolve dict(texto, altura_mm, bbox_mm, folga_mm, traco_mm, aviso): `altura_mm`
    é a altura nominal da fonte; `folga_mm` é a menor sobra até a borda da área
    (>= 0); `traco_mm` é a perna estimada da letra e `aviso`, o texto de
    `aviso_traco()` (None se o traço passa de 0,8 mm).
    """
    P = adsk.core.Point3D.create
    x0, y0, x1, y1 = area
    livre_l, livre_a = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def criar(alt, dx=0.0, dy=0.0):
        # caixa larga de propósito: estreita, o Fusion quebra a linha no espaço
        # ("Maria Clara" vira duas linhas) e o tamanho passa a depender da quebra
        meia_l = max(livre_l, 2 * alt * len(texto)) / 2
        meia_a = max(livre_a, 1.5 * alt) / 2
        ti = sk.sketchTexts.createInput2(texto, cm(alt))
        ti.setAsMultiLine(P(cm(cx + dx - meia_l), cm(cy + dy - meia_a), 0),
                          P(cm(cx + dx + meia_l), cm(cy + dy + meia_a), 0),
                          adsk.core.HorizontalAlignments.CenterHorizontalAlignment,
                          adsk.core.VerticalAlignments.MiddleVerticalAlignment, 0)
        ti.fontName = fonte
        st = sk.sketchTexts.add(ti)
        bb = st.boundingBox
        return st, (bb.minPoint.x * 10, bb.minPoint.y * 10, bb.maxPoint.x * 10, bb.maxPoint.y * 10)

    alt = prop_max * livre_a
    for _ in range(10):
        st, bb = criar(alt)
        fator = fator_texto(bb[2] - bb[0], bb[3] - bb[1], livre_l, livre_a)
        if fator >= 1 - 1e-3:
            break
        st.deleteMe()
        alt *= fator * 0.97
    else:
        raise RuntimeError('texto não coube depois de 10 tentativas')

    dx, dy = cx - (bb[0] + bb[2]) / 2, cy - (bb[1] + bb[3]) / 2
    if abs(dx) > 0.05 or abs(dy) > 0.05:
        st.deleteMe()
        st, bb = criar(alt, dx, dy)
    folga = min(folgas_texto(bb, area))
    if folga < -1e-2:
        raise RuntimeError(f'texto passou {-folga:.2f} mm da área livre depois de centrar')
    return dict(texto=st, altura_mm=alt,
                bbox_mm=[round(bb[2] - bb[0], 2), round(bb[3] - bb[1], 2)],
                folga_mm=round(max(folga, 0.0), 2),
                traco_mm=round(traco_estimado(fonte, alt), 2), aviso=aviso_traco(fonte, alt))


def caixa_dos_corpos(root, prefixo=''):
    """Bounding box, em cm, dos corpos cujo nome começa com `prefixo` ('slot2_texto')."""
    caixas = []
    for b in root.bRepBodies:
        if b.name.startswith(prefixo):
            bb = b.boundingBox
            caixas.append((bb.minPoint.x, bb.minPoint.y, bb.minPoint.z,
                           bb.maxPoint.x, bb.maxPoint.y, bb.maxPoint.z))
    if not caixas:
        raise ValueError(f'nenhum corpo começa com {prefixo!r}')
    return juntar_caixas(caixas)


def enquadrar(caixa, vista='cima', margem=1.2, aspecto=1.6):
    """Aplica `camera_na_caixa()` (caixa em cm) na viewport ativa."""
    c = camera_na_caixa(caixa, vista, margem, aspecto)
    P, V = adsk.core.Point3D.create, adsk.core.Vector3D.create
    vp = adsk.core.Application.get().activeViewport
    cam = vp.camera
    cam.cameraType = adsk.core.CameraTypes.OrthographicCameraType
    cam.isSmoothTransition = False
    cam.isFitView = False
    cam.target, cam.eye, cam.upVector = P(*c['alvo']), P(*c['olho']), V(*c['cima'])
    cam.setExtents(c['largura'], c['altura'])
    vp.camera = cam
    vp.refresh()


def zoom_no_detalhe(root, prefixo='', vista='cima', margem=1.2):
    """Põe a câmera nos corpos de `prefixo` (texto, menor detalhe) para o screenshot.

    Depois tire o screenshot com `direction: "current"` e 800 x 500. Vista com nome
    (`front`, `back`) gira a câmera mas mantém o zoom: rode `fit()` antes dela.
    Câmera não é geometria, o documento não muda. Devolve a caixa enquadrada em mm.
    """
    caixa = caixa_dos_corpos(root, prefixo)
    enquadrar(caixa, vista, margem)
    return [round(v * 10, 2) for v in caixa]


def vista_em_corte(root, prefixo='', eixo='x', margem=1.15):
    """Corta ao meio os corpos de `prefixo` com uma section analysis e enquadra o corte.

    Para peça oca (caixa, vaso, organizador): mostra parede, piso e aba sem mexer na
    geometria, porque a análise não entra na timeline. O plano é perpendicular a
    `eixo` ('x' ou 'y') no meio da caixa dos corpos; fica a metade do lado negativo,
    vista de frente para o corte e de cima. Tire o screenshot com `direction:
    "current"` e apague com `vista_em_corte_fim()` (ou `deleteMe()`) logo depois,
    para o documento terminar como estava. Devolve a SectionAnalysis.
    """
    planos = {'x': root.yZConstructionPlane, 'y': root.xZConstructionPlane}
    i = 'xy'.index(eixo)
    caixa = caixa_dos_corpos(root, prefixo)
    meio = (caixa[i] + caixa[i + 3]) / 2
    sa = adsk.fusion.Design.cast(root.parentDesign).analyses.sectionAnalyses
    corte = sa.add(sa.createInput(planos[eixo], meio))
    metade = list(caixa)
    metade[i + 3] = meio
    vista = (1, -0.6, 0.8) if eixo == 'x' else (0.6, 1, 0.8)
    enquadrar(metade, vista, margem)
    return corte


def vista_em_corte_fim(root):
    """Apaga toda section analysis e volta a câmera à peça inteira."""
    sa = adsk.fusion.Design.cast(root.parentDesign).analyses.sectionAnalyses
    for k in reversed(range(sa.count)):
        sa.item(k).deleteMe()
    adsk.core.Application.get().activeViewport.fit()
