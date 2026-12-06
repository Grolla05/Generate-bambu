"""Organizador de gaveta em grade: bandeja aberta com divisórias, uma cor.

slot1 = bandeja. Mude só o bloco de parâmetros e rode o arquivo inteiro com
fusion_mcp_execute (featureType "script"), com HELPERS apontando para a pasta helpers/
da skill. Parede e divisória têm a mesma espessura, em camadas (fica múltipla de 0,12 e
acima dos 0,8 mm de fdm-a1.md); cada divisória é uma extrusão própria somada à bandeja.
Cantos de dentro arredondados: fillet vertical de RAIO_CANTO por fora antes do shell
(canto de dentro com RAIO_CANTO - parede) e RAIO_FUNDO no fundo, no pé e na junta das
divisórias, onde a sujeira junta.
FUNDO_VAZADO = True abre uma grade de furos hexagonais no fundo de cada compartimento
(gaveta leve, menos plástico), com fundo inteiro junto das paredes e divisórias.
EMPILHAVEL = True faz a bandeja encaixar dentro da de baixo: os ENCAIXE_CAMADAS de baixo
ficam recuados parede + FOLGA_PILHA por fora (entram na boca da bandeja de baixo) e sobem
para a medida cheia num degrau a 45° (sem balanço na impressão); as divisórias param
ENCAIXE_CAMADAS abaixo da borda, para o fundo da de cima não bater nelas. Pede
RAIO_CANTO maior: o canto de dentro do degrau é RAIO_CANTO - parede - folga - parede.
"""
import importlib
import json
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
COMPRIMENTO = 150.0
LARGURA = 100.0
ALTURA_CAMADAS = 334   # 334 x 0,12 = 40,08 mm
PAREDE_CAMADAS = 13    # 13 x 0,12 = 1,56 mm (parede, fundo e divisória)
COLUNAS = 3
LINHAS = 2
COR = '#16a085'
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'fillet'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.6    # na borda e nas divisórias; menor que meia parede
RAIO_CANTO = 4.0       # canto vertical por fora; maior que a parede; 0 = canto vivo
RAIO_FUNDO = 1.5       # fundo, pé e junta das divisórias (1 a 2 mm); 0 desliga
FUNDO_VAZADO = False   # True: furos hexagonais no fundo de cada compartimento
FURO_HEX = 6.0         # mm entre faces do hexágono
BARRA_HEX = 2.0        # mm de plástico entre furos, 0,8 no mínimo
EMPILHAVEL = False     # True: encaixa uma bandeja dentro da outra
ENCAIXE_CAMADAS = 42   # 42 x 0,12 = 5,04 mm de degrau (o reto entra na de baixo)
FOLGA_PILHA = 0.3      # por lado, entre o degrau e a boca da bandeja de baixo
# ----------------------------------------------------------------------------

HELPERS = r'<pasta da skill>/helpers'   # o agente troca pela pasta real da skill
CAMADA = 0.12
NB = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
TAPER_45 = '-45 deg'   # conicidade que estreita a extrusão para baixo (conferida no Fusion)
JOIN = adsk.fusion.FeatureOperations.JoinFeatureOperation
CUT = adsk.fusion.FeatureOperations.CutFeatureOperation


def carregar_kit():
    """Importa helpers/fusion_kit.py da skill, sempre recarregado.

    Rodando o arquivo de dentro da skill, acha a pasta sozinho; colado no
    fusion_mcp_execute, precisa de HELPERS com a pasta helpers/ real.
    """
    pasta = HELPERS
    if pasta.startswith('<'):
        try:
            pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, 'helpers')
        except NameError:
            pasta = ''
    pasta = os.path.normpath(pasta) if pasta else ''
    if not pasta or not os.path.isfile(os.path.join(pasta, 'fusion_kit.py')):
        raise RuntimeError(f'fusion_kit.py não encontrado em {pasta!r}: '
                           'ponha em HELPERS a pasta helpers/ da skill')
    if pasta not in sys.path:
        sys.path.insert(0, pasta)
    import fusion_kit
    return importlib.reload(fusion_kit)


def run(context):
    parede = PAREDE_CAMADAS * CAMADA
    if parede < 0.8:
        raise RuntimeError('parede abaixo de 0,8 mm some no slicer')
    if COLUNAS < 1 or LINHAS < 1:
        raise RuntimeError('COLUNAS e LINHAS começam em 1')

    kit = carregar_kit()
    raio_dentro = kit.checar_raio_canto(RAIO_CANTO, parede, min(COMPRIMENTO, LARGURA))
    kit.checar_raio_fundo(RAIO_FUNDO, raio_dentro)
    degrau = parede + FOLGA_PILHA   # recuo do encaixe por fora: parede de baixo + folga
    encaixe = ENCAIXE_CAMADAS * CAMADA
    if EMPILHAVEL:
        if encaixe < degrau + 2.0:
            raise RuntimeError(f'encaixe de {encaixe:.2f} mm: o trecho reto (sem o degrau de '
                               f'{degrau:.2f} mm a 45°) fica abaixo de 2 mm; aumente '
                               'ENCAIXE_CAMADAS')
        if encaixe >= ALTURA_CAMADAS * CAMADA / 2:
            raise RuntimeError('encaixe passa de metade da altura: diminua ENCAIXE_CAMADAS')
        # canto de fora do degrau tem RAIO_CANTO - degrau; o de dentro, menos a parede
        kit.checar_raio_fundo(RAIO_FUNDO, kit.checar_raio_canto(RAIO_CANTO - degrau, parede))
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures
    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('altura', VI.createByString(f'{ALTURA_CAMADAS} * camada'), 'mm', 'bandeja')
    up.add('parede', VI.createByString(f'{PAREDE_CAMADAS} * camada'), 'mm', 'parede e fundo')

    sk = root.sketches.add(root.xYConstructionPlane)
    if not EMPILHAVEL:
        sk.sketchCurves.sketchLines.addCenterPointRectangle(
            P(0, 0, 0), P(cm(COMPRIMENTO / 2), cm(LARGURA / 2), 0))
        bandeja = ext.addSimple(sk.profiles.item(0), VI.createByString('altura'),
                                NB).bodies.item(0)
        # fillet vertical antes do shell: o shell herda, canto de dentro com raio - parede
        kit.fillet_cantos(bandeja, RAIO_CANTO)
    else:
        up.add('encaixe', VI.createByString(f'{ENCAIXE_CAMADAS} * camada'), 'mm', 'degrau')
        # miolo recuado da altura toda, medida cheia do degrau para cima e, entre os dois,
        # 45° descendo do degrau (o shell abaixo herda tudo, cantos arredondados no sketch)
        kit.retangulo_arredondado(sk, (0, 0), COMPRIMENTO / 2 - degrau, LARGURA / 2 - degrau,
                                  RAIO_CANTO - degrau)
        bandeja = ext.addSimple(sk.profiles.item(0), VI.createByString('altura'),
                                NB).bodies.item(0)
        plano_degrau = kit.plano_em(root, 'encaixe')
        for distancia, conicidade in (('altura - encaixe', None), (f'{degrau} mm', TAPER_45)):
            skd = root.sketches.add(plano_degrau)
            kit.retangulo_arredondado(skd, (0, 0), COMPRIMENTO / 2, LARGURA / 2, RAIO_CANTO)
            ei = ext.createInput(skd.profiles.item(0), JOIN)
            if conicidade is None:
                ei.setDistanceExtent(False, VI.createByString(distancia))
            else:
                ei.setOneSideExtent(
                    adsk.fusion.DistanceExtentDefinition.create(VI.createByString(distancia)),
                    adsk.fusion.ExtentDirections.NegativeExtentDirection,
                    VI.createByString(conicidade))
            ei.participantBodies = [bandeja]
            ext.add(ei)
    bandeja.name = 'slot1_bandeja'
    # empilhável: cópia do bloco ainda maciço (o contorno de fora com o degrau) para aparar
    # as divisórias, que vão até a parede de cima e furariam o degrau recuado embaixo
    molde = None
    if EMPILHAVEL and (COLUNAS > 1 or LINHAS > 1):
        molde = root.features.copyPasteBodies.add(bandeja).bodies.item(0)
    topo = max(bandeja.faces, key=lambda f: f.centroid.z)
    faces = adsk.core.ObjectCollection.create()
    faces.add(topo)
    si = root.features.shellFeatures.createInput(faces, False)
    si.insideThickness = VI.createByString('parede')
    root.features.shellFeatures.add(si)
    meio_c, meio_l = COMPRIMENTO / 2 - parede, LARGURA / 2 - parede
    kit.chanfro_base(bandeja, CHANFRO_BASE, parede)

    # divisórias: do fundo (z = parede) até a borda, uma extrusão por divisória
    plano = kit.plano_em(root, 'parede')
    retangulos = []
    for i in range(1, COLUNAS):
        x = -meio_c + 2 * meio_c * i / COLUNAS
        retangulos.append(((x, 0), (x + parede / 2, meio_l)))
    for j in range(1, LINHAS):
        y = -meio_l + 2 * meio_l * j / LINHAS
        retangulos.append(((0, y), (meio_c, y + parede / 2)))
    for (cx, cy), (qx, qy) in retangulos:
        skd = root.sketches.add(plano)
        skd.sketchCurves.sketchLines.addCenterPointRectangle(
            P(cm(cx), cm(cy), 0), P(cm(qx), cm(qy), 0))
        di = ext.createInput(skd.profiles.item(0), JOIN)
        di.setDistanceExtent(False, VI.createByString(
            'altura - parede - encaixe' if EMPILHAVEL else 'altura - parede'))
        di.participantBodies = [bandeja]
        ext.add(di)
    if molde is not None:
        ferramenta = adsk.core.ObjectCollection.create()
        ferramenta.add(molde)
        ci = root.features.combineFeatures.createInput(bandeja, ferramenta)
        ci.operation = adsk.fusion.FeatureOperations.IntersectFeatureOperation
        root.features.combineFeatures.add(ci)
    # fundo × parede, fundo × divisória e divisória × parede: um fillet só
    kit.fillet_interno(bandeja, RAIO_FUNDO)
    # depois das divisórias: a boca de cada compartimento é um contorno só no topo
    kit.acabamento_topo(bandeja, ACABAMENTO_TOPO, ACABAMENTO_MM, None, parede)
    if EMPILHAVEL and retangulos:   # divisória rebaixada: o topo dela fica abaixo da borda
        z_div = ALTURA_CAMADAS * CAMADA - encaixe
        concavas = {ed.entityToken for ed in kit.arestas_concavas(bandeja)}
        topo_div = []
        for ed in bandeja.edges:
            bb = ed.boundingBox
            if (abs(bb.minPoint.z * 10 - z_div) > 1e-3 or abs(bb.maxPoint.z * 10 - z_div) > 1e-3
                    or ed.faces.count != 2 or ed.entityToken in concavas):
                continue
            n1, n2 = (f.evaluator.getNormalAtPoint(ed.pointOnEdge)[1] for f in ed.faces)
            if n1.dotProduct(n2) < 0.985:   # aresta viva, não emenda de fillet
                topo_div.append(ed)
        kit.acabamento_arestas(bandeja, topo_div, ACABAMENTO_TOPO, ACABAMENTO_MM)
    grade = None
    if FUNDO_VAZADO:   # por último: chanfrar e arredondar com 180 furos leva ~30 s a mais
        passo_c, passo_l = 2 * meio_c / COLUNAS, 2 * meio_l / LINHAS
        centros = [(-meio_c + (i + 0.5) * passo_c, -meio_l + (j + 0.5) * passo_l)
                   for i in range(COLUNAS) for j in range(LINHAS)]
        # furo começa depois do fillet do fundo, com 0,8 mm de fundo plano antes
        margem = max(kit.MARGEM_HEX, RAIO_FUNDO + kit.PAREDE_AVISO_MM)
        if EMPILHAVEL:   # junto da parede o fundo encolhe o degrau
            margem += degrau
        g = kit.grade_hex(bandeja, centros, (passo_c - parede, passo_l - parede), parede,
                          FURO_HEX, BARRA_HEX, margem)
        grade = {k: g[k] for k in ('furos', 'nx', 'ny', 'furo_mm', 'barra_mm', 'aberto_pct')}
    kit.colorir(bandeja, COR)

    app.activeViewport.fit()
    print(json.dumps(dict(peca='organizador_gaveta', divisorias=len(retangulos),
                          compartimento_mm=[round(2 * meio_c / COLUNAS - parede, 1),
                                            round(2 * meio_l / LINHAS - parede, 1)],
                          fundo_vazado=grade,
                          empilhavel=dict(encaixe_mm=round(encaixe, 2),
                                          afunda_mm=round(encaixe - degrau + FOLGA_PILHA, 2),
                                          divisoria_abaixo_da_borda_mm=round(encaixe, 2))
                          if EMPILHAVEL else None,
                          total_mm=[COMPRIMENTO, LARGURA, round(ALTURA_CAMADAS * CAMADA, 2)],
                          slots={1: COR}), ensure_ascii=False))
