"""Porta-cartão de visita de mesa: base, borda da frente e encosto, duas cores.

slot1 = base, slot2 = borda e encosto. Os cartões (90 × 50 mm) ficam em pé no vão
entre a borda e o encosto. Mude só o bloco de parâmetros e rode o arquivo inteiro com
fusion_mcp_execute (featureType "script"), com HELPERS apontando para a pasta helpers/
da skill.
"""
import importlib
import json
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
COMPRIMENTO = 100.0
PROFUNDIDADE = 40.0
ESPESSURA = 3.0        # borda e encosto
VAO_MIN = 15.0         # vão mínimo para o maço de cartões
BASE_CAMADAS = 30      # 30 x 0,12 = 3,60 mm
BORDA_CAMADAS = 100    # 100 x 0,12 = 12,00 mm acima da base
ENCOSTO_CAMADAS = 250  # 250 x 0,12 = 30,00 mm acima da base
COR_BASE = '#2c3e50'
COR_PAREDES = '#ecf0f1'
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'fillet'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.8    # no topo da borda e do encosto; menor que ESPESSURA / 2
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
    vao = PROFUNDIDADE - 2 * ESPESSURA
    if vao < VAO_MIN:
        raise RuntimeError(f'vão de {vao:.1f} mm não cabe os cartões: aumente PROFUNDIDADE')
    if BORDA_CAMADAS >= ENCOSTO_CAMADAS:
        raise RuntimeError('a borda precisa ser mais baixa que o encosto')

    kit = carregar_kit()
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures
    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('base', VI.createByString(f'{BASE_CAMADAS} * camada'), 'mm', 'base')
    up.add('borda', VI.createByString(f'{BORDA_CAMADAS} * camada'), 'mm', 'borda da frente')
    up.add('encosto', VI.createByString(f'{ENCOSTO_CAMADAS} * camada'), 'mm', 'encosto')

    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchLines.addTwoPointRectangle(
        P(cm(-COMPRIMENTO / 2), 0, 0), P(cm(COMPRIMENTO / 2), cm(PROFUNDIDADE), 0))
    base = ext.addSimple(sk.profiles.item(0), VI.createByString('base'), NB).bodies.item(0)
    base.name = 'slot1_base'
    kit.chanfro_base(base, CHANFRO_BASE, BASE_CAMADAS * CAMADA)
    kit.colorir(base, COR_BASE)

    plano = kit.plano_em(root, 'base')
    paredes = []
    for y0, altura, nome in ((0, 'borda', 'slot2_borda'),
                             (PROFUNDIDADE - ESPESSURA, 'encosto', 'slot2_encosto')):
        skp = root.sketches.add(plano)
        skp.sketchCurves.sketchLines.addTwoPointRectangle(
            P(cm(-COMPRIMENTO / 2), cm(y0), 0), P(cm(COMPRIMENTO / 2), cm(y0 + ESPESSURA), 0))
        corpo = ext.addSimple(skp.profiles.item(0), VI.createByString(altura), NB).bodies.item(0)
        corpo.name = nome
        # a base não leva: borda e encosto ficam rente à beira dela (margem 0)
        kit.acabamento_topo(corpo, ACABAMENTO_TOPO, ACABAMENTO_MM, None, ESPESSURA)
        kit.colorir(corpo, COR_PAREDES)
        paredes.append(corpo)

    app.activeViewport.fit()
    print(json.dumps(dict(peca='porta_cartao', vao_mm=round(vao, 2),
                          total_mm=[COMPRIMENTO, PROFUNDIDADE,
                                    round((BASE_CAMADAS + ENCOSTO_CAMADAS) * CAMADA, 2)],
                          slots={1: COR_BASE, 2: COR_PAREDES}), ensure_ascii=False))
