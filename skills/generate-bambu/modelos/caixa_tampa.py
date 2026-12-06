"""Caixa com tampa de encaixe: dois corpos lado a lado na mesa, uma cor por padrão.

slot1 = caixa (extrusão + shell aberto em cima) e tampa (placa + aba que entra na
caixa com `folga`). Com COR_TAMPA diferente, a tampa vai para o slot2 e o JSON
avisa o custo: as duas peças dividem as mesmas alturas, então toda camada da tampa
(TAMPA_CAMADAS + ABA_CAMADAS, ~67) troca de filamento por região. Para duas cores
sem esse custo, imprima caixa e tampa em placas separadas. A tampa sai deitada, com
a aba para cima: vire-a depois de impressa. Mude só o bloco de parâmetros e rode
o arquivo inteiro com fusion_mcp_execute (featureType "script"), com HELPERS
apontando para a pasta helpers/ da skill. Cantos arredondados: fillet vertical de
RAIO_CANTO por fora antes do shell (o canto de dentro sai com RAIO_CANTO - parede),
RAIO_FUNDO no fundo de dentro, e a aba da tampa com o raio de dentro menos a `folga`.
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
RAIO_CANTO = 4.0       # canto vertical por fora; maior que a parede; 0 = canto vivo
RAIO_FUNDO = 1.5       # fundo de dentro (1 a 2 mm); 0 desliga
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
    raio_dentro = kit.checar_raio_canto(RAIO_CANTO, parede, min(COMPRIMENTO, LARGURA))
    kit.checar_raio_fundo(RAIO_FUNDO, raio_dentro)
    # sem RAIO_CANTO, o fillet do fundo também pega o canto vertical de dentro
    raio_dentro = raio_dentro or RAIO_FUNDO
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
    # fillet vertical antes do shell: o shell herda, canto de dentro com raio - parede
    kit.fillet_cantos(caixa, RAIO_CANTO)
    topo = max(caixa.faces, key=lambda f: f.centroid.z)
    faces = adsk.core.ObjectCollection.create()
    faces.add(topo)
    si = root.features.shellFeatures.createInput(faces, False)
    si.insideThickness = VI.createByString('parede')
    root.features.shellFeatures.add(si)
    kit.fillet_interno(caixa, RAIO_FUNDO)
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
    kit.fillet_cantos(tampa, RAIO_CANTO)   # mesmo canto de fora da caixa

    # aba: anel retangular por dentro da parede da caixa, menos a folga; o canto segue
    # o de dentro da caixa menos a folga (folga igual também no canto)
    meia_c = COMPRIMENTO / 2 - parede - FOLGA
    meia_l = LARGURA / 2 - parede - FOLGA
    raio_aba = max(0.0, raio_dentro - FOLGA)
    sk3 = root.sketches.add(kit.plano_em(root, 'tampa'))
    kit.retangulo_arredondado(sk3, (cx, 0), meia_c, meia_l, raio_aba)
    kit.retangulo_arredondado(sk3, (cx, 0), meia_c - ABA_PAREDE, meia_l - ABA_PAREDE,
                              max(0.0, raio_aba - ABA_PAREDE))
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
                          raio_canto_mm=dict(fora=RAIO_CANTO, dentro=round(raio_dentro, 2),
                                             aba=round(raio_aba, 2), fundo=RAIO_FUNDO),
                          total_mm=[2 * COMPRIMENTO + VAO, LARGURA,
                                    round(ALTURA_CAMADAS * CAMADA, 2)],
                          camadas_com_troca=camadas_com_troca, aviso=aviso,
                          slots={1: COR_CAIXA, slot_tampa: cor_tampa}), ensure_ascii=False))
