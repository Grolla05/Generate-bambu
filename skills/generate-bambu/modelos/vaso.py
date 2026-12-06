"""Vaso: revolução do perfil da parede, uma cor.

slot1 = vaso. Mude só o bloco de parâmetros e rode o arquivo inteiro com
fusion_mcp_execute (featureType "script"), com HELPERS apontando para a pasta
helpers/ da skill. O perfil fica no plano XZ, onde o Y do sketch é o −Z do
mundo: por isso as alturas entram negativas no sketch. Parede inclinada mais de
45° da vertical pede suporte, e o script recusa.
"""
import importlib
import json
import math
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
ALTURA_CAMADAS = 667   # 667 x 0,12 = 80,04 mm
RAIO_BASE = 30.0       # raio externo no pé
RAIO_TOPO = 40.0       # raio externo na boca
PAREDE = 1.6           # espessura horizontal (4 linhas de 0,4)
PISO_CAMADAS = 10      # 10 x 0,12 = 1,20 mm
COR = '#c0392b'
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
# ----------------------------------------------------------------------------

HELPERS = r'<pasta da skill>/helpers'   # o agente troca pela pasta real da skill
CAMADA = 0.12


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
    altura = ALTURA_CAMADAS * CAMADA
    piso = PISO_CAMADAS * CAMADA
    inclinacao = math.degrees(math.atan2(abs(RAIO_TOPO - RAIO_BASE), altura))
    if inclinacao > 45:
        raise RuntimeError(f'parede a {inclinacao:.0f}° da vertical pede suporte; '
                           'aproxime RAIO_BASE de RAIO_TOPO ou aumente a altura')
    if PAREDE < 0.8:
        raise RuntimeError('PAREDE abaixo de 0,8 mm não imprime com bico de 0,4')

    kit = carregar_kit()
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create

    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('altura', VI.createByString(f'{ALTURA_CAMADAS} * camada'), 'mm', 'vaso')
    up.add('piso', VI.createByString(f'{PISO_CAMADAS} * camada'), 'mm', 'fundo')

    # raio externo na altura do piso, para a parede interna seguir a inclinação
    r_piso = RAIO_BASE + (RAIO_TOPO - RAIO_BASE) * piso / altura
    # (raio, altura) em mm; no sketch vira (x, -z)
    perfil = [(0, 0), (RAIO_BASE, 0), (RAIO_TOPO, altura), (RAIO_TOPO - PAREDE, altura),
              (r_piso - PAREDE, piso), (0, piso)]

    sk = root.sketches.add(root.xZConstructionPlane)
    L = sk.sketchCurves.sketchLines
    pts = [P(cm(r), cm(-z), 0) for r, z in perfil]
    for a, b in zip(pts, pts[1:] + pts[:1], strict=True):
        L.addByTwoPoints(a, b)
    eixo = L.addByTwoPoints(P(0, 0, 0), P(0, cm(-altura), 0))
    eixo.isConstruction = True

    rv = root.features.revolveFeatures
    ri = rv.createInput(sk.profiles.item(0), eixo,
                        adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    ri.setAngleExtent(False, VI.createByString('360 deg'))
    vaso = rv.add(ri).bodies.item(0)
    vaso.name = 'slot1_vaso'
    kit.chanfro_base(vaso, CHANFRO_BASE, piso)
    kit.colorir(vaso, COR)

    bb = vaso.boundingBox
    z0, z1 = bb.minPoint.z * 10, bb.maxPoint.z * 10
    if abs(z0) > 1e-3 or abs(z1 - altura) > 1e-3:
        raise RuntimeError(f'vaso de z {z0:.2f} a {z1:.2f} mm: o perfil saiu invertido')

    app.activeViewport.fit()
    print(json.dumps(dict(peca='vaso', inclinacao_graus=round(inclinacao, 1),
                          total_mm=[2 * RAIO_TOPO, 2 * RAIO_TOPO, round(altura, 2)],
                          slots={1: COR}), ensure_ascii=False))
