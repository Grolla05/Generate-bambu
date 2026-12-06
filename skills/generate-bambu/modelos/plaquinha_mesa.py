"""Plaquinha de mesa (casamento, evento): placa com nome e dois pés de encaixe.

slot1 = placa e pés, slot2 = nome (uma letra por corpo, todas slot2_). Tudo sai deitado
na mesma placa de impressão: a placa com o nome em relevo e, embaixo dela, dois pés com
um rasgo da espessura da placa mais a folga. Depois é só encaixar. Mude só o bloco de
parâmetros e rode o arquivo inteiro com fusion_mcp_execute (featureType "script"), com
HELPERS apontando para a pasta helpers/ da skill.

O rasgo do pé sai inclinado ANGULO graus da vertical (0 = placa em pé, reta), e a placa
encaixada fica reclinada para trás, boa de ler sentado. O limite é 45°: a parede do rasgo
fica em balanço com esse ângulo na impressão, e até 45° imprime sem suporte. O script
estima se a placa inclinada tomba o pé para trás e para com erro. Nome em várias linhas
com '\\n' no TEXTO ('Ana & Leo\\nMesa 7'): as linhas saem centradas e encolhem juntas.
"""
import importlib
import json
import math
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
TEXTO = 'Ana & Leo\nMesa 7'  # '\n' quebra a linha
LARGURA = 100.0
ALTURA = 45.0
MARGEM = 5.0
BASE_CAMADAS = 25      # 25 x 0,12 = 3,00 mm (espessura da placa)
RELEVO_CAMADAS = 7     # 7 x 0,12 = 0,84 mm
PE = (30.0, 16.0)      # comprimento x largura de cada pé
PE_CAMADAS = 100       # 100 x 0,12 = 12,00 mm
RASGO_CAMADAS = 67     # 67 x 0,12 = 8,04 mm de profundidade do rasgo
ANGULO = 15.0          # placa reclinada, em graus da vertical: 0 (em pé) a 45
FOLGA = 0.2            # por lado, encaixe justo (fdm-a1.md)
VAO = 8.0              # distância entre a placa e os pés na mesa
FONTE = 'Arial Black'
TEXTO_MIN_MM = 8.0
TEXTO_PROP_MAX = 0.6     # letra <= 60% da altura livre
COR_PLACA = '#ffffff'
COR_TEXTO = '#b8860b'
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'fillet'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.8    # menor que MARGEM; vale para placa e pés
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
    espessura = BASE_CAMADAS * CAMADA
    rasgo = espessura + 2 * FOLGA
    if RASGO_CAMADAS >= PE_CAMADAS:
        raise RuntimeError('o rasgo atravessa o pé: diminua RASGO_CAMADAS')
    if not 0 <= ANGULO <= 45:
        raise RuntimeError(f'ANGULO de {ANGULO}°: acima de 45° a parede do rasgo pede suporte')
    a = math.radians(ANGULO)
    prof = RASGO_CAMADAS * CAMADA
    meio = rasgo / 2 / math.cos(a)        # meia largura do rasgo na horizontal
    desvio = prof * math.tan(a) / 2       # o rasgo anda isto para cada lado do meio do pé
    if desvio + meio > PE[1] / 2 - 0.8:
        raise RuntimeError('o rasgo deixa parede de menos de 0,8 mm no pé: aumente PE ou '
                           'diminua ANGULO')
    # tomba? centro de massa da placa (meio dela, no eixo do rasgo) contra os dois pés
    placa_cm = -desvio + (ALTURA / 2) * math.sin(a)
    v_placa, v_pes = LARGURA * ALTURA * espessura, 2 * PE[0] * PE[1] * PE_CAMADAS * CAMADA
    if v_placa * placa_cm / (v_placa + v_pes) > 0.75 * PE[1] / 2:
        raise RuntimeError(f'com {ANGULO}° a placa leva o pé para trás e tomba: aumente PE '
                           '(largura) ou diminua ANGULO')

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
    up.add('relevo', VI.createByString(f'{RELEVO_CAMADAS} * camada'), 'mm', 'texto')
    up.add('pe', VI.createByString(f'{PE_CAMADAS} * camada'), 'mm', 'pé')
    up.add('rasgo', VI.createByString(f'{RASGO_CAMADAS} * camada'), 'mm', 'rasgo do pé')
    up.add('folga', VI.createByString(f'{FOLGA} mm'), 'mm', 'encaixe')

    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchLines.addCenterPointRectangle(
        P(0, 0, 0), P(cm(LARGURA / 2), cm(ALTURA / 2), 0))
    placa = ext.addSimple(sk.profiles.item(0), VI.createByString('base'), NB).bodies.item(0)
    placa.name = 'slot1_placa'
    kit.chanfro_base(placa, CHANFRO_BASE, espessura, FACE_NA_MESA, MARGEM)
    kit.acabamento_topo(placa, ACABAMENTO_TOPO, ACABAMENTO_MM, MARGEM, espessura,
                        FACE_NA_MESA)
    kit.colorir(placa, COR_PLACA)

    sk2 = root.sketches.add(kit.plano_em(root, 'base'))
    area = (-LARGURA / 2 + MARGEM, -ALTURA / 2 + MARGEM, LARGURA / 2 - MARGEM, ALTURA / 2 - MARGEM)
    texto = kit.texto_que_cabe(sk2, TEXTO, area, FONTE, TEXTO_PROP_MAX)
    alt = texto['altura_mm']
    if alt < TEXTO_MIN_MM:
        raise RuntimeError(f'texto a {alt:.1f} mm fica abaixo de {TEXTO_MIN_MM} mm: '
                           'encurte o texto ou aumente LARGURA')
    if kit.estilo_embutido(estilo):
        letras = kit.embutir(placa, texto['texto'], EMBUTIDO_CAMADAS)
    else:
        letras = ext.addSimple(texto['texto'], VI.createByString('relevo'), NB)
    for i in range(letras.bodies.count):
        b = letras.bodies.item(i)
        b.name = f'slot2_texto_{i + 1}'
        kit.colorir(b, COR_TEXTO)
    if FACE_NA_MESA:   # só a placa vira; os pés continuam em pé, como estão
        kit.face_na_mesa(root, [placa, *letras.bodies], 'base')

    # pés embaixo da placa; o rasgo é um paralelogramo no plano YZ, inclinado ANGULO
    # graus, cortado ao longo do pé (fundo reto em z = pe - rasgo)
    y_pe = -ALTURA / 2 - VAO - PE[1] / 2
    z_pe = PE_CAMADAS * CAMADA
    z_fundo, z_topo = z_pe - prof, z_pe + 1.0

    def eixo(z):   # meio do rasgo na altura z: passa pelo meio do pé na metade do rasgo
        return y_pe + (z - (z_pe - prof / 2)) * math.tan(a)

    secao = [(eixo(z_fundo) - meio, z_fundo), (eixo(z_fundo) + meio, z_fundo),
             (eixo(z_topo) + meio, z_topo), (eixo(z_topo) - meio, z_topo)]
    for i, x in enumerate((-LARGURA / 4, LARGURA / 4)):
        skp = root.sketches.add(root.xYConstructionPlane)
        skp.sketchCurves.sketchLines.addCenterPointRectangle(
            P(cm(x), cm(y_pe), 0), P(cm(x + PE[0] / 2), cm(y_pe + PE[1] / 2), 0))
        pe = ext.addSimple(skp.profiles.item(0), VI.createByString('pe'), NB).bodies.item(0)
        pe.name = f'slot1_pe_{i + 1}'
        skr = root.sketches.add(root.yZConstructionPlane)
        cantos = [skr.modelToSketchSpace(P(0, cm(y), cm(z))) for y, z in secao]
        for q0, q1 in zip(cantos, cantos[1:] + cantos[:1], strict=True):
            skr.sketchCurves.sketchLines.addByTwoPoints(q0, q1)
        ri = ext.createInput(skr.profiles.item(0), CUT)
        ri.setSymmetricExtent(VI.createByString(f'{LARGURA + 2 * PE[0]} mm'), True)
        ri.participantBodies = [pe]
        ext.add(ri)
        kit.chanfro_base(pe, CHANFRO_BASE, None)
        kit.acabamento_topo(pe, ACABAMENTO_TOPO, ACABAMENTO_MM, None, (PE[1] - rasgo) / 2)
        kit.colorir(pe, COR_PLACA)

    app.activeViewport.fit()
    print(json.dumps(dict(peca='plaquinha_mesa', texto_mm=round(alt, 2),
                          bbox_texto_mm=texto['bbox_mm'], folga_texto_mm=texto['folga_mm'],
                          traco_texto_mm=texto['traco_mm'], aviso_texto=texto['aviso'],
                          contraste_texto=round(kit.contraste(COR_TEXTO, COR_PLACA), 1),
                          aviso_contraste=kit.aviso_contraste(COR_TEXTO, COR_PLACA),
                          rasgo_mm=round(rasgo, 2), angulo_graus=ANGULO,
                          total_mm=[LARGURA, round(ALTURA + VAO + PE[1], 2),
                                    round(PE_CAMADAS * CAMADA, 2)],
                          estilo_cor=estilo, face_na_mesa=FACE_NA_MESA,
                          aviso_face=kit.aviso_face_na_mesa(FACE_NA_MESA, FONTE, alt),
                          slots={1: COR_PLACA, 2: COR_TEXTO}), ensure_ascii=False))
