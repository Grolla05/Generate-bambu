"""Chaveiro com contorno do nome: a base segue as letras, com argola na ponta.

slot1 = base (contorno do nome + argola), slot2 = nome (uma letra por corpo, todas slot2_).
Mude só o bloco de parâmetros e rode o arquivo inteiro com fusion_mcp_execute
(featureType "script"), com HELPERS apontando para a pasta helpers/ da skill.
O nome encolhe até caber em LARGURA_MAX x ALTURA_MAX (bounding box real, centrado
pela forma); a base é o contorno de fora das letras com OFFSET de folga, o miolo das
letras (o, a, e) vira base junto, e uma ponte por baixo do nome garante base inteira
mesmo com espaço largo entre as palavras. A argola fica à esquerda, tangente à
primeira letra. Abaixo de TEXTO_MIN_MM o script para com erro.
"""
import importlib
import json
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
NOME = 'Felipe'
LARGURA_MAX = 75.0     # largura máxima do nome
ALTURA_MAX = 12.0      # altura máxima do nome (acento e descendente contam)
OFFSET = 2.5           # borda da base em volta das letras (2 a 3 mm)
FECHO = 1.5            # fresta da base mais estreita que 2 x FECHO fecha (pernas do A)
RAIO_CANTO = 0.3       # canto vivo da letra arredondado antes do offset: sem espinho
FURO = 4.5             # diâmetro do furo da argola
PAREDE_ARGOLA = 2.5    # anel em volta do furo
BASE_CAMADAS = 25      # 25 x 0,12 = 3,00 mm
RELEVO_CAMADAS = 7     # 7 x 0,12 = 0,84 mm
FONTE = 'Arial Black'  # fonte grossa: traço folgado para o relevo
TEXTO_MIN_MM = 6.0
TEXTO_PROP_MAX = 1.0   # a área já é a do nome: a letra pode ocupar a altura toda
COR_BASE = '#1f4e9c'
COR_TEXTO = '#ffffff'
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'fillet'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.8    # menor que OFFSET: o nome não fica sobre a curva
ESTILO_COR = 'relevo'  # 'relevo' (por cima) ou 'embutido' (rente ao topo, liso)
EMBUTIDO_CAMADAS = 4   # 4 x 0,12 = 0,48 mm de cor embutida (3 a 5)
FACE_NA_MESA = False   # True: face decorada na mesa (placa texturizada), cor embutida
# ----------------------------------------------------------------------------

HELPERS = r'<pasta da skill>/helpers'   # o agente troca pela pasta real da skill
CAMADA = 0.12
NB = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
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
    kit = carregar_kit()
    estilo = kit.estilo_da_face(ESTILO_COR, FACE_NA_MESA)   # na mesa, sempre embutido
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures

    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('base', VI.createByString(f'{BASE_CAMADAS} * camada'), 'mm', 'base')
    up.add('relevo', VI.createByString(f'{RELEVO_CAMADAS} * camada'), 'mm', 'nome')

    area = (-LARGURA_MAX / 2, -ALTURA_MAX / 2, LARGURA_MAX / 2, ALTURA_MAX / 2)

    # base: o mesmo nome no plano da mesa vira corpo provisório, e o contorno, offset
    sk = root.sketches.add(root.xYConstructionPlane)
    guia = kit.texto_que_cabe(sk, NOME, area, FONTE, TEXTO_PROP_MAX)
    alt = guia['altura_mm']
    if alt < TEXTO_MIN_MM:
        raise RuntimeError(f'nome a {alt:.1f} mm fica abaixo de {TEXTO_MIN_MM} mm: '
                           'encurte o nome ou aumente LARGURA_MAX')
    bb = guia['texto'].boundingBox
    x0, y0 = bb.minPoint.x * 10, bb.minPoint.y * 10
    x1, y1 = bb.maxPoint.x * 10, bb.maxPoint.y * 10
    cy = (y0 + y1) / 2
    # contorno OFFSET + FECHO para fora e depois FECHO para dentro: fecha fresta
    sk_fora, pontos = kit.contorno_offset(root, guia['texto'], OFFSET + FECHO, RAIO_CANTO)
    # ponte por baixo do nome: base inteira mesmo com espaço largo entre palavras
    meia_ponte = min(OFFSET, (y1 - y0) / 4) + FECHO
    sk_fora.sketchCurves.sketchLines.addTwoPointRectangle(
        P(cm(x0 + OFFSET), cm(cy - meia_ponte), 0), P(cm(x1 - OFFSET), cm(cy + meia_ponte), 0))
    # argola tangente à primeira letra, na altura do meio do nome
    raio = FURO / 2 + PAREDE_ARGOLA
    xa = kit.x_tangente(pontos, cy, raio)
    sk_fora.sketchCurves.sketchCircles.addByCenterRadius(P(cm(xa), cm(cy), 0), cm(raio + FECHO))
    perfis = adsk.core.ObjectCollection.create()
    for i in range(sk_fora.profiles.count):
        perfis.add(sk_fora.profiles.item(i))
    sk_base, _ = kit.contorno_offset(root, perfis, -FECHO, FECHO)
    if sk_base.profiles.count != 1:
        raise RuntimeError(f'base saiu em {sk_base.profiles.count} pedaços: aumente OFFSET')
    base = ext.addSimple(sk_base.profiles.item(0), VI.createByString('base'), NB).bodies.item(0)
    base.name = 'slot1_base'

    # furo da argola
    sk_furo = root.sketches.add(root.xYConstructionPlane)
    sk_furo.sketchCurves.sketchCircles.addByCenterRadius(P(cm(xa), cm(cy), 0), cm(FURO / 2))
    corte = ext.createInput(sk_furo.profiles.item(0), CUT)
    corte.setDistanceExtent(False, VI.createByString('base'))
    corte.participantBodies = [base]
    ext.add(corte)
    kit.chanfro_base(base, CHANFRO_BASE, BASE_CAMADAS * CAMADA, FACE_NA_MESA, OFFSET)
    kit.acabamento_topo(base, ACABAMENTO_TOPO, ACABAMENTO_MM, OFFSET, BASE_CAMADAS * CAMADA,
                        FACE_NA_MESA)
    kit.colorir(base, COR_BASE)

    # nome em relevo, num plano no topo da base, no mesmo lugar do guia
    sk2 = root.sketches.add(kit.plano_em(root, 'base'))
    texto = kit.texto_que_cabe(sk2, NOME, area, FONTE, TEXTO_PROP_MAX)
    if kit.estilo_embutido(estilo):
        letras = kit.embutir(base, texto['texto'], EMBUTIDO_CAMADAS)
    else:
        letras = ext.addSimple(texto['texto'], VI.createByString('relevo'), NB)
    for i in range(letras.bodies.count):
        b = letras.bodies.item(i)
        b.name = f'slot2_texto_{i + 1}'
        kit.colorir(b, COR_TEXTO)

    bbb = base.boundingBox
    if FACE_NA_MESA:
        kit.face_na_mesa(root)   # gira 180° em Y: a cor vai a z = 0
    app.activeViewport.fit()
    print(json.dumps(dict(peca='chaveiro_contorno', texto_mm=round(texto['altura_mm'], 2),
                          bbox_texto_mm=texto['bbox_mm'], folga_texto_mm=texto['folga_mm'],
                          traco_texto_mm=texto['traco_mm'], aviso_texto=texto['aviso'],
                          contraste_texto=round(kit.contraste(COR_TEXTO, COR_BASE), 1),
                          aviso_contraste=kit.aviso_contraste(COR_TEXTO, COR_BASE),
                          total_mm=[round((bbb.maxPoint.x - bbb.minPoint.x) * 10, 2),
                                    round((bbb.maxPoint.y - bbb.minPoint.y) * 10, 2),
                                    round((BASE_CAMADAS + (estilo == 'relevo')
                                           * RELEVO_CAMADAS) * CAMADA, 2)],
                          argola_mm=dict(centro=[round(xa, 2), round(cy, 2)], furo=FURO,
                                         externo=round(2 * raio, 2)),
                          estilo_cor=estilo, face_na_mesa=FACE_NA_MESA,
                          aviso_face=kit.aviso_face_na_mesa(FACE_NA_MESA, FONTE,
                                                            texto['altura_mm']),
                          slots={1: COR_BASE, 2: COR_TEXTO}), ensure_ascii=False))
