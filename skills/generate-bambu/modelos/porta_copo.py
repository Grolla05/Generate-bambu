"""Porta-copo redondo: disco com borda e texto em relevo, duas cores.

slot1 = disco, slot2 = borda + texto (mesma cor, mesmo slot).
Mude só o bloco de parâmetros e rode o arquivo inteiro com fusion_mcp_execute
(featureType "script"), com HELPERS apontando para a pasta helpers/ da skill.
Chanfro na aresta de baixo contra empenamento. O texto encolhe até caber no
miolo; TEXTO = '' deixa só a borda.
"""
import importlib
import json
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
DIAMETRO = 90.0
TEXTO = 'Casa'
BORDA = 3.0            # largura do anel em relevo
RECUO = 1.0            # distância do anel até a beira do disco
MARGEM = 4.0           # folga entre anel e texto
BASE_CAMADAS = 30      # 30 x 0,12 = 3,60 mm
RELEVO_CAMADAS = 6     # 6 x 0,12 = 0,72 mm
CHANFRO = 0.6
FONTE = 'Arial Black'
TEXTO_MIN_MM = 6.0
TEXTO_PROP_MAX = 0.6     # letra <= 60% da altura livre
COR_BASE = '#2d6a4f'
COR_RELEVO = '#f1c40f'
# ----------------------------------------------------------------------------

HELPERS = r'<pasta da skill>/helpers'   # o agente troca pela pasta real da skill
CAMADA = 0.12
NB = adsk.fusion.FeatureOperations.NewBodyFeatureOperation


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
    kit = carregar_kit()
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures

    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('base', VI.createByString(f'{BASE_CAMADAS} * camada'), 'mm', 'disco')
    up.add('relevo', VI.createByString(f'{RELEVO_CAMADAS} * camada'), 'mm', 'borda e texto')

    raio = DIAMETRO / 2
    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(raio))
    disco = ext.addSimple(sk.profiles.item(0), VI.createByString('base'), NB).bodies.item(0)
    disco.name = 'slot1_base'

    # chanfro só na aresta circular de baixo (z = 0), antes do relevo
    arestas = adsk.core.ObjectCollection.create()
    for ed in disco.edges:
        if abs(ed.boundingBox.maxPoint.z) < 1e-6:
            arestas.add(ed)
    ci = root.features.chamferFeatures.createInput2()
    ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(
        arestas, VI.createByString(f'{CHANFRO} mm'), True)
    root.features.chamferFeatures.add(ci)
    kit.colorir(disco, COR_BASE)

    plano = kit.plano_em(root, 'base')

    # anel: dois círculos, o perfil de menor área é o anel
    r_fora = raio - RECUO
    r_dentro = r_fora - BORDA
    sk2 = root.sketches.add(plano)
    sk2.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(r_fora))
    sk2.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(r_dentro))
    anel_prof = kit.perfil_por_area(sk2, maior=False)
    anel = ext.addSimple(anel_prof, VI.createByString('relevo'), NB).bodies.item(0)
    anel.name = 'slot2_borda'
    kit.colorir(anel, COR_RELEVO)

    alt, texto = None, {}
    if TEXTO:
        # retângulo inscrito no miolo: largura 2·r·cos30, altura r (folgado)
        r_livre = r_dentro - MARGEM
        meia = r_livre * 0.866
        sk3 = root.sketches.add(plano)
        area = (-meia, -r_livre / 2, meia, r_livre / 2)
        texto = kit.texto_que_cabe(sk3, TEXTO, area, FONTE, TEXTO_PROP_MAX)
        alt = texto['altura_mm']
        if alt < TEXTO_MIN_MM:
            raise RuntimeError(f'texto a {alt:.1f} mm fica abaixo de {TEXTO_MIN_MM} mm: '
                               'encurte o texto ou aumente DIAMETRO')
        letras = ext.addSimple(texto['texto'], VI.createByString('relevo'), NB)
        for i in range(letras.bodies.count):
            b = letras.bodies.item(i)
            b.name = f'slot2_texto_{i + 1}'
            kit.colorir(b, COR_RELEVO)

    app.activeViewport.fit()
    print(json.dumps(dict(peca='porta_copo', texto_mm=alt and round(alt, 2),
                          bbox_texto_mm=texto.get('bbox_mm'),
                          folga_texto_mm=texto.get('folga_mm'),
                          total_mm=[DIAMETRO, DIAMETRO,
                                    round((BASE_CAMADAS + RELEVO_CAMADAS) * CAMADA, 2)],
                          slots={1: COR_BASE, 2: COR_RELEVO}), ensure_ascii=False))
