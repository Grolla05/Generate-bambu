"""Suporte de celular de mesa, uma cor, impresso deitado de lado.

slot1 = suporte. O perfil (base, encosto inclinado e borda da frente) é desenhado no
plano XY e extrudado na largura: impresso assim não tem balanço nenhum e as camadas
correm ao longo do encosto, que é onde ele faz força. Mude só o bloco de parâmetros e
rode o arquivo inteiro com fusion_mcp_execute (featureType "script"), com HELPERS
apontando para a pasta helpers/ da skill.
"""
import importlib
import json
import math
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
PROFUNDIDADE = 80.0    # comprimento da base
ESPESSURA = 5.0        # base, encosto e borda
ANGULO = 65.0          # encosto em relação à mesa, em graus
ENCOSTO = 90.0         # comprimento do encosto
APOIO = 12.0           # vão para a espessura do celular com capa
BORDA = 12.0           # altura da borda da frente
LARGURA_CAMADAS = 584  # 584 x 0,12 = 70,08 mm (impresso de lado: é a altura em Z)
COR = '#34495e'
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'chanfro'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.5    # na lateral de cima, igual ao chanfro de baixo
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


def poligono(sk, pontos, cm, P):
    """Linhas fechadas ligando os pontos (mm), ponto a ponto, num perfil só."""
    linhas = sk.sketchCurves.sketchLines
    primeira = anterior = None
    for x, y in pontos[1:] + pontos[:1]:
        inicio = anterior.endSketchPoint if anterior else P(cm(pontos[0][0]), cm(pontos[0][1]), 0)
        if primeira is not None and (x, y) == pontos[0]:
            anterior = linhas.addByTwoPoints(anterior.endSketchPoint, primeira.startSketchPoint)
            break
        anterior = linhas.addByTwoPoints(inicio, P(cm(x), cm(y), 0))
        primeira = primeira or anterior


def run(context):
    a = math.radians(ANGULO)
    w = ESPESSURA / math.sin(a)
    xa = ESPESSURA + APOIO
    dx, dy = ENCOSTO * math.cos(a), ENCOSTO * math.sin(a)
    if xa + w + dx > PROFUNDIDADE:
        raise RuntimeError('o encosto passa do fim da base e o suporte tomba: aumente '
                           'PROFUNDIDADE ou o ANGULO')
    pontos = [(0, 0), (PROFUNDIDADE, 0), (PROFUNDIDADE, ESPESSURA), (xa + w, ESPESSURA),
              (xa + w + dx, ESPESSURA + dy), (xa + dx, ESPESSURA + dy), (xa, ESPESSURA),
              (ESPESSURA, ESPESSURA), (ESPESSURA, BORDA), (0, BORDA)]

    kit = carregar_kit()
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures
    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('largura', VI.createByString(f'{LARGURA_CAMADAS} * camada'), 'mm', 'largura')

    sk = root.sketches.add(root.xYConstructionPlane)
    poligono(sk, pontos, cm, P)
    corpo = ext.addSimple(sk.profiles.item(0), VI.createByString('largura'), NB).bodies.item(0)
    corpo.name = 'slot1_suporte'
    kit.chanfro_base(corpo, CHANFRO_BASE, ESPESSURA)
    kit.acabamento_topo(corpo, ACABAMENTO_TOPO, ACABAMENTO_MM, None, ESPESSURA)
    kit.colorir(corpo, COR)

    app.activeViewport.fit()
    print(json.dumps(dict(peca='suporte_celular',
                          total_mm=[PROFUNDIDADE, round(ESPESSURA + dy, 2),
                                    round(LARGURA_CAMADAS * CAMADA, 2)],
                          slots={1: COR}), ensure_ascii=False))
