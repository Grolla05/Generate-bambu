"""Caixa com tampa de encaixe: dois corpos lado a lado na mesa, uma cor por padrão.

slot1 = caixa (extrusão + shell aberto em cima) e tampa (placa + aba que entra na
caixa com `folga`). Com COR_TAMPA diferente, a tampa vai para o slot2 e o JSON
avisa o custo: as duas peças dividem as mesmas alturas, então toda camada da tampa
(TAMPA_CAMADAS + ABA_CAMADAS, ~67) troca de filamento por região. Para duas cores
sem esse custo, imprima caixa e tampa em placas separadas. A tampa sai deitada, com
a aba para cima: vire-a depois de impressa. Mude só o bloco de parâmetros e rode
o arquivo inteiro com fusion_mcp_execute (featureType "script"), com HELPERS
apontando para a pasta helpers/ da skill. Cantos retos de propósito: com fillet na caixa, a aba
precisaria do mesmo raio interno menos a folga.
"""
import importlib
import json
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
COMPRIMENTO = 80.0     # externo
LARGURA = 60.0         # externo
ALTURA_CAMADAS = 334   # 334 x 0,12 = 40,08 mm
PAREDE_CAMADAS = 14    # 14 x 0,12 = 1,68 mm, vale para parede e fundo
TAMPA_CAMADAS = 17     # 17 x 0,12 = 2,04 mm
ABA_CAMADAS = 50       # 50 x 0,12 = 6,00 mm
ABA_PAREDE = 1.6       # espessura da aba
FOLGA = 0.2            # encaixe justo; 0,3 para solto (fdm-a1.md)
VAO = 10.0             # distância entre caixa e tampa na mesa
COR_CAIXA = '#34495e'
COR_TAMPA = None       # None = cor da caixa (1 slot, sem troca); outra cor = slot2
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'fillet'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.6    # na boca da caixa; menor que meia parede
# ----------------------------------------------------------------------------

HELPERS = r'<pasta da skill>/helpers'   # o agente troca pela pasta real da skill
CAMADA = 0.12
NB = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
JOIN = adsk.fusion.FeatureOperations.JoinFeatureOperation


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
    if ABA_CAMADAS * CAMADA >= ALTURA_CAMADAS * CAMADA - parede:
        raise RuntimeError('a aba é mais alta que o vão interno da caixa')

    cor_tampa = COR_TAMPA or COR_CAIXA
    slot_tampa = 1 if cor_tampa.lower() == COR_CAIXA.lower() else 2
    # lado a lado, a tampa inteira divide camadas com a caixa: cada uma troca de cor
    camadas_com_troca = (TAMPA_CAMADAS + ABA_CAMADAS) if slot_tampa == 2 else 0
    aviso = (f'{camadas_com_troca} camadas com troca de filamento (caixa e tampa lado a '
             'lado em cores diferentes): use a mesma cor ou imprima em duas placas'
             ) if camadas_com_troca else None

    kit = carregar_kit()
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures

    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('altura', VI.createByString(f'{ALTURA_CAMADAS} * camada'), 'mm', 'caixa')
    up.add('parede', VI.createByString(f'{PAREDE_CAMADAS} * camada'), 'mm', 'parede e fundo')
    up.add('tampa', VI.createByString(f'{TAMPA_CAMADAS} * camada'), 'mm', 'placa da tampa')
    up.add('aba', VI.createByString(f'{ABA_CAMADAS} * camada'), 'mm', 'aba de encaixe')
    up.add('folga', VI.createByString(f'{FOLGA} mm'), 'mm', 'encaixe')

    # caixa: bloco cheio, depois shell tirando a face de cima
    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchLines.addCenterPointRectangle(
        P(0, 0, 0), P(cm(COMPRIMENTO / 2), cm(LARGURA / 2), 0))
    caixa = ext.addSimple(sk.profiles.item(0), VI.createByString('altura'), NB).bodies.item(0)
    caixa.name = 'slot1_caixa'
    topo = max(caixa.faces, key=lambda f: f.centroid.z)
    faces = adsk.core.ObjectCollection.create()
    faces.add(topo)
    si = root.features.shellFeatures.createInput(faces, False)
    si.insideThickness = VI.createByString('parede')
    root.features.shellFeatures.add(si)
    # depois do shell: só o contorno de fora fica em z = 0
    kit.chanfro_base(caixa, CHANFRO_BASE, parede)
    kit.acabamento_topo(caixa, ACABAMENTO_TOPO, ACABAMENTO_MM, None, parede)
    kit.colorir(caixa, COR_CAIXA)

    # tampa, ao lado da caixa em x
    cx = COMPRIMENTO + VAO
    sk2 = root.sketches.add(root.xYConstructionPlane)
    sk2.sketchCurves.sketchLines.addCenterPointRectangle(
        P(cm(cx), 0, 0), P(cm(cx + COMPRIMENTO / 2), cm(LARGURA / 2), 0))
    tampa = ext.addSimple(sk2.profiles.item(0), VI.createByString('tampa'), NB).bodies.item(0)
    tampa.name = f'slot{slot_tampa}_tampa'

    # aba: anel retangular por dentro da parede da caixa, menos a folga
    meia_c = COMPRIMENTO / 2 - parede - FOLGA
    meia_l = LARGURA / 2 - parede - FOLGA
    sk3 = root.sketches.add(kit.plano_em(root, 'tampa'))
    R = sk3.sketchCurves.sketchLines.addCenterPointRectangle
    R(P(cm(cx), 0, 0), P(cm(cx + meia_c), cm(meia_l), 0))
    R(P(cm(cx), 0, 0), P(cm(cx + meia_c - ABA_PAREDE), cm(meia_l - ABA_PAREDE), 0))
    anel = kit.perfil_por_area(sk3, maior=False)
    ai = ext.createInput(anel, JOIN)
    ai.setDistanceExtent(False, VI.createByString('aba'))
    ai.participantBodies = [tampa]
    ext.add(ai)
    # a face de baixo da tampa é a de cima depois de montada: a mais vista
    kit.chanfro_base(tampa, CHANFRO_BASE, TAMPA_CAMADAS * CAMADA)
    kit.colorir(tampa, cor_tampa)

    app.activeViewport.fit()
    print(json.dumps(dict(peca='caixa_tampa',
                          caixa_mm=[COMPRIMENTO, LARGURA, round(ALTURA_CAMADAS * CAMADA, 2)],
                          aba_mm=[round(2 * meia_c, 2), round(2 * meia_l, 2)],
                          total_mm=[2 * COMPRIMENTO + VAO, LARGURA,
                                    round(ALTURA_CAMADAS * CAMADA, 2)],
                          camadas_com_troca=camadas_com_troca, aviso=aviso,
                          slots={1: COR_CAIXA, slot_tampa: cor_tampa}), ensure_ascii=False))
