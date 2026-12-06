"""Tag de mala ou mochila: placa com rasgo para a alça e nome em relevo, duas cores.

slot1 = placa, slot2 = nome (uma letra por corpo, todas slot2_). Mude só o bloco de
parâmetros e rode o arquivo inteiro com fusion_mcp_execute (featureType "script"), com
HELPERS apontando para a pasta helpers/ da skill. O nome encolhe até caber ao lado do
rasgo; abaixo de TEXTO_MIN_MM o script para com erro. O rasgo é a fenda da fita ou da
alça, com as pontas em meia-lua: a fita corre sem enroscar nem gastar num canto vivo.
"""
import importlib
import json
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
NOME = 'Maria Clara'
LARGURA = 85.0
ALTURA = 45.0
RAIO_CANTO = 6.0
RASGO = (5.0, 22.0)    # largura x comprimento da fenda da fita (pontas redondas)
MARGEM = 4.0
BASE_CAMADAS = 25      # 25 x 0,12 = 3,00 mm
RELEVO_CAMADAS = 7     # 7 x 0,12 = 0,84 mm
FONTE = 'Arial Black'
TEXTO_MIN_MM = 6.0
TEXTO_PROP_MAX = 0.6     # letra <= 60% da altura livre
COR_BASE = '#c0392b'
COR_TEXTO = '#ffffff'
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'fillet'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.8    # menor que MARGEM: o nome não fica sobre a curva
ESTILO_COR = 'relevo'  # 'relevo' (por cima) ou 'embutido' (rente ao topo, liso)
EMBUTIDO_CAMADAS = 4   # 4 x 0,12 = 0,48 mm de cor embutida (3 a 5)
FACE_NA_MESA = False   # True: face decorada na mesa (placa texturizada), cor embutida
# ----------------------------------------------------------------------------

HELPERS = r'<pasta da skill>/helpers'   # o agente troca pela pasta real da skill
CAMADA = 0.12
NB = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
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
    if RASGO[1] > ALTURA - 2 * MARGEM:
        raise RuntimeError('o rasgo não cabe na altura da tag')
    if RASGO[1] <= RASGO[0]:
        raise RuntimeError('a fenda precisa ser mais comprida que larga')

    kit = carregar_kit()
    estilo = kit.estilo_da_face(ESTILO_COR, FACE_NA_MESA)   # na mesa, sempre embutido
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures
    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('base', VI.createByString(f'{BASE_CAMADAS} * camada'), 'mm', 'placa')
    up.add('relevo', VI.createByString(f'{RELEVO_CAMADAS} * camada'), 'mm', 'nome')

    x_rasgo = -LARGURA / 2 + MARGEM + RASGO[0] / 2
    sk = root.sketches.add(root.xYConstructionPlane)
    R = sk.sketchCurves.sketchLines.addCenterPointRectangle
    R(P(0, 0, 0), P(cm(LARGURA / 2), cm(ALTURA / 2), 0))
    # fenda com as pontas em meia-lua
    r, h = RASGO[0] / 2, RASGO[1] / 2 - RASGO[0] / 2
    L = sk.sketchCurves.sketchLines.addByTwoPoints
    A = sk.sketchCurves.sketchArcs.addByThreePoints
    L(P(cm(x_rasgo - r), cm(-h), 0), P(cm(x_rasgo - r), cm(h), 0))
    L(P(cm(x_rasgo + r), cm(-h), 0), P(cm(x_rasgo + r), cm(h), 0))
    A(P(cm(x_rasgo - r), cm(h), 0), P(cm(x_rasgo), cm(h + r), 0), P(cm(x_rasgo + r), cm(h), 0))
    A(P(cm(x_rasgo - r), cm(-h), 0), P(cm(x_rasgo), cm(-h - r), 0),
      P(cm(x_rasgo + r), cm(-h), 0))
    base = ext.addSimple(kit.perfil_por_area(sk), VI.createByString('base'), NB).bodies.item(0)
    base.name = 'slot1_base'

    # arredonda só os quatro cantos de fora: o rasgo é estreito demais para o raio
    cantos = adsk.core.ObjectCollection.create()
    for ed in kit.arestas_verticais(base):
        g = ed.startVertex.geometry
        if abs(abs(g.x) - cm(LARGURA / 2)) < 1e-6 and abs(abs(g.y) - cm(ALTURA / 2)) < 1e-6:
            cantos.add(ed)
    fi = root.features.filletFeatures.createInput()
    fi.edgeSetInputs.addConstantRadiusEdgeSet(cantos, VI.createByString(f'{RAIO_CANTO} mm'), True)
    root.features.filletFeatures.add(fi)
    kit.chanfro_base(base, CHANFRO_BASE, BASE_CAMADAS * CAMADA, FACE_NA_MESA, MARGEM)
    kit.acabamento_topo(base, ACABAMENTO_TOPO, ACABAMENTO_MM, MARGEM, BASE_CAMADAS * CAMADA,
                        FACE_NA_MESA)
    kit.colorir(base, COR_BASE)

    sk2 = root.sketches.add(kit.plano_em(root, 'base'))
    x0 = x_rasgo + RASGO[0] / 2 + MARGEM
    x1 = LARGURA / 2 - MARGEM
    area = (x0, -ALTURA / 2 + MARGEM, x1, ALTURA / 2 - MARGEM)
    texto = kit.texto_que_cabe(sk2, NOME, area, FONTE, TEXTO_PROP_MAX)
    alt = texto['altura_mm']
    if alt < TEXTO_MIN_MM:
        raise RuntimeError(f'nome a {alt:.1f} mm fica abaixo de {TEXTO_MIN_MM} mm: '
                           'encurte o nome ou aumente LARGURA')
    if kit.estilo_embutido(estilo):
        letras = kit.embutir(base, texto['texto'], EMBUTIDO_CAMADAS)
    else:
        letras = ext.addSimple(texto['texto'], VI.createByString('relevo'), NB)
    for i in range(letras.bodies.count):
        b = letras.bodies.item(i)
        b.name = f'slot2_texto_{i + 1}'
        kit.colorir(b, COR_TEXTO)

    if FACE_NA_MESA:
        kit.face_na_mesa(root)   # gira 180° em Y: a cor vai a z = 0
    app.activeViewport.fit()
    print(json.dumps(dict(peca='tag_nome', texto_mm=round(alt, 2),
                          bbox_texto_mm=texto['bbox_mm'], folga_texto_mm=texto['folga_mm'],
                          traco_texto_mm=texto['traco_mm'], aviso_texto=texto['aviso'],
                          contraste_texto=round(kit.contraste(COR_TEXTO, COR_BASE), 1),
                          aviso_contraste=kit.aviso_contraste(COR_TEXTO, COR_BASE),
                          total_mm=[LARGURA, ALTURA,
                                    round((BASE_CAMADAS + (estilo == 'relevo')
                                           * RELEVO_CAMADAS) * CAMADA, 2)],
                          estilo_cor=estilo, face_na_mesa=FACE_NA_MESA,
                          aviso_face=kit.aviso_face_na_mesa(FACE_NA_MESA, FONTE, alt),
                          slots={1: COR_BASE, 2: COR_TEXTO}), ensure_ascii=False))
