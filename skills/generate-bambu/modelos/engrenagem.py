"""Engrenagem reta paramétrica (dente evolvente), uma cor.

slot1 = engrenagem. Mude só o bloco de parâmetros e rode o arquivo inteiro com
fusion_mcp_execute (featureType "script"), com HELPERS apontando para a pasta helpers/
da skill. O perfil do dente é a evolvente amostrada em PONTOS_FLANCO pontos por flanco;
módulo abaixo de 1 mm faz dente que o bico de 0,4 mm não resolve, e o script para.
O furo leva rasgo de chaveta (CHAVETA = largura x profundidade além do furo, padrão
DIN 6885 do eixo de 8 mm); (0, 0) deixa o furo liso. O rasgo é reto na vertical: imprime
sem balanço.
"""
import importlib
import json
import math
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
MODULO = 2.0           # diâmetro primitivo = MODULO x DENTES
DENTES = 20
ANGULO_PRESSAO = 20.0  # graus
FURO = 8.0             # eixo
CHAVETA = (2.0, 1.0)   # rasgo da chaveta: largura x profundidade além do furo; (0, 0) desliga
ESPESSURA_CAMADAS = 50  # 50 x 0,12 = 6,00 mm
PONTOS_FLANCO = 6
COR = '#e67e22'
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'chanfro'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.4    # na ponta do dente (~1,4 mm de largura no módulo 2)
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


def _inv(raio, raio_base):
    """Ângulo da evolvente no raio dado (radianos)."""
    a = math.acos(min(1.0, raio_base / raio))
    return math.tan(a) - a


def perfil_dentes():
    """Contorno (mm) da engrenagem inteira, sentido anti-horário."""
    rp = MODULO * DENTES / 2
    rb = rp * math.cos(math.radians(ANGULO_PRESSAO))
    ra, rf = rp + MODULO, rp - 1.25 * MODULO
    r0 = max(rb, rf)
    meio = math.pi / (2 * DENTES) + _inv(rp, rb)
    raios = [r0 + (ra - r0) * i / (PONTOS_FLANCO - 1) for i in range(PONTOS_FLANCO)]
    pontos = []
    for k in range(DENTES):
        c = 2 * math.pi * k / DENTES
        direito = [(r, c - (meio - _inv(r, rb))) for r in raios]
        esquerdo = [(r, c + (meio - _inv(r, rb))) for r in reversed(raios)]
        # Pé do dente: desce do início da evolvente até o raio de pé (se ele for menor).
        pe = r0 - rf > 1e-6
        pe_direito = [(rf, direito[0][1])] if pe else []
        pe_esquerdo = [(rf, esquerdo[-1][1])] if pe else []
        polar = pe_direito + direito + esquerdo + pe_esquerdo
        pontos += [(round(r * math.cos(t), 4), round(r * math.sin(t), 4)) for r, t in polar]
    return pontos, ra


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
    if MODULO < 1.0 or DENTES < 8:
        raise RuntimeError('use MODULO >= 1 mm e DENTES >= 8: dente menor não imprime')
    pontos, ra = perfil_dentes()
    if FURO >= 2 * (MODULO * DENTES / 2 - 1.25 * MODULO) - 2:
        raise RuntimeError('o furo come o pé do dente: diminua FURO')
    if CHAVETA[0] and (CHAVETA[0] >= FURO or CHAVETA[1] <= 0):
        raise RuntimeError('chaveta mais larga que o furo ou sem profundidade')
    if CHAVETA[0] and FURO / 2 + CHAVETA[1] > MODULO * DENTES / 2 - 1.25 * MODULO - 1.5:
        raise RuntimeError('o rasgo da chaveta chega a menos de 1,5 mm do pé do dente: '
                           'diminua CHAVETA ou FURO')

    kit = carregar_kit()
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures
    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('espessura', VI.createByString(f'{ESPESSURA_CAMADAS} * camada'), 'mm', 'engrenagem')

    sk = root.sketches.add(root.xYConstructionPlane)
    poligono(sk, pontos, cm, P)
    sk.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(FURO / 2))
    if CHAVETA[0]:   # rasgo somado ao furo: o perfil de maior área continua o da engrenagem
        sk.sketchCurves.sketchLines.addTwoPointRectangle(
            P(cm(-CHAVETA[0] / 2), 0, 0), P(cm(CHAVETA[0] / 2), cm(FURO / 2 + CHAVETA[1]), 0))
    corpo = ext.addSimple(kit.perfil_por_area(sk), VI.createByString('espessura'),
                          NB).bodies.item(0)
    corpo.name = 'slot1_engrenagem'
    kit.chanfro_base(corpo, CHANFRO_BASE, ESPESSURA_CAMADAS * CAMADA)
    kit.acabamento_topo(corpo, ACABAMENTO_TOPO, ACABAMENTO_MM, None, ESPESSURA_CAMADAS * CAMADA)
    kit.colorir(corpo, COR)

    app.activeViewport.fit()
    print(json.dumps(dict(peca='engrenagem', diametro_externo_mm=round(2 * ra, 2),
                          diametro_primitivo_mm=MODULO * DENTES,
                          chaveta_mm=list(CHAVETA) if CHAVETA[0] else None,
                          total_mm=[round(2 * ra, 2), round(2 * ra, 2),
                                    round(ESPESSURA_CAMADAS * CAMADA, 2)],
                          slots={1: COR}), ensure_ascii=False))
