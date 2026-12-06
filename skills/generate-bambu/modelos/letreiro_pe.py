"""Topo de bolo ou letreiro em pé: letras unidas por uma barra de base, duas cores.

slot1 = estrutura (letras + barra + palitos, um corpo só) e pés, slot2 = face das letras
(uma letra por corpo, todas slot2_). Mude só o bloco de parâmetros e rode o arquivo
inteiro com fusion_mcp_execute (featureType "script"), com HELPERS apontando para a
pasta helpers/ da skill.

Imprime DEITADO, com a face para cima: a letra é uma extrusão reta do contorno, então
nenhuma parte fica em balanço e nada pede suporte (em pé, o braço do T, a perna do r e
o alto do o ficariam no ar). Depois de impresso, fica em pé:
- MODO = 'bolo': dois palitos pontudos descem da barra e espetam no bolo;
- MODO = 'mesa': sem palitos, a barra encaixa em dois pés com rasgo (impressos na
  mesma placa, como os da `plaquinha_mesa.py`).

A barra passa por baixo de todas as letras, cobrindo SOBREPOSICAO acima da linha de
base, e une tudo num corpo só. Pedaço que não toca a barra (pingo do i, acento, hífen)
cairia solto: o script para com erro e diz quantos. Use maiúsculas sem acento ou troque
a letra. O texto encolhe até caber em LARGURA x ALTURA_TEXTO; abaixo de TEXTO_MIN_MM
para com erro. COR_FACE = '' tira a face e deixa a peça de uma cor.
"""
import importlib
import json
import math
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
TEXTO = 'Ana & Leo'
MODO = 'bolo'          # 'bolo' (palitos) ou 'mesa' (pés com rasgo)
LARGURA = 140.0        # largura máxima do texto
ALTURA_TEXTO = 40.0    # altura máxima do texto (acento e descendente contam)
ESPESSURA_CAMADAS = 25  # 25 x 0,12 = 3,00 mm de estrutura
RELEVO_CAMADAS = 9     # 9 x 0,12 = 1,08 mm de face colorida por cima das letras
BARRA = 6.0            # altura da barra abaixo da linha de base
SOBREPOSICAO = 3.0     # quanto a barra sobe dentro das letras
BARRA_SOBRA = 3.0      # barra além da primeira e da última letra
PALITOS = 2            # MODO 'bolo': quantos palitos
PALITO = (6.0, 60.0)   # largura x comprimento de cada palito (com a ponta)
PONTA_GRAUS = 60.0     # ângulo da ponta do palito
PE = (30.0, 16.0)      # MODO 'mesa': comprimento x largura de cada pé
PE_CAMADAS = 84        # 84 x 0,12 = 10,08 mm
RASGO_CAMADAS = 42     # 42 x 0,12 = 5,04 mm de rasgo, menor que a barra
FOLGA = 0.2            # por lado, encaixe justo (fdm-a1.md)
VAO = 8.0              # distância entre a peça e os pés na mesa
FONTE = 'Arial Black'
TEXTO_MIN_MM = 10.0    # letra que fica em pé: traço grosso, não quebra
TEXTO_PROP_MAX = 0.85  # a área é só das letras: não precisa do respiro de 60 %
COR_BASE = '#1a1a1a'
COR_FACE = '#d4af37'   # '' = uma cor só
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'fillet'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.5    # menor que meia face (RELEVO_CAMADAS)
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
    espessura = ESPESSURA_CAMADAS * CAMADA
    rasgo = espessura + 2 * FOLGA
    if MODO not in ('bolo', 'mesa'):
        raise RuntimeError(f"MODO {MODO!r}: use 'bolo' ou 'mesa'")
    if MODO == 'mesa':
        if RASGO_CAMADAS * CAMADA > BARRA + SOBREPOSICAO - 1.0:
            raise RuntimeError('o rasgo do pé passa da barra e morde as letras: diminua '
                               'RASGO_CAMADAS ou aumente BARRA')
        if RASGO_CAMADAS >= PE_CAMADAS or rasgo >= PE[1] - 2 * 0.8:
            raise RuntimeError('o rasgo atravessa o pé ou deixa parede de menos de 0,8 mm')
    ponta = PALITO[0] / 2 / math.tan(math.radians(PONTA_GRAUS / 2))
    if MODO == 'bolo' and (PALITOS < 1 or ponta >= PALITO[1]):
        raise RuntimeError('palito sem tamanho para a ponta: aumente PALITO ou PONTA_GRAUS')

    kit = carregar_kit()
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures
    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('espessura', VI.createByString(f'{ESPESSURA_CAMADAS} * camada'), 'mm', 'estrutura')
    up.add('relevo', VI.createByString(f'{RELEVO_CAMADAS} * camada'), 'mm', 'face')

    # 1. letras deitadas na mesa, um corpo por pedaço
    area = (-LARGURA / 2, 0.0, LARGURA / 2, ALTURA_TEXTO)
    sk = root.sketches.add(root.xYConstructionPlane)
    texto = kit.texto_que_cabe(sk, TEXTO, area, FONTE, TEXTO_PROP_MAX)
    alt = texto['altura_mm']
    if alt < TEXTO_MIN_MM:
        raise RuntimeError(f'letra a {alt:.1f} mm fica abaixo de {TEXTO_MIN_MM} mm: '
                           'encurte o texto ou aumente LARGURA')
    letras = ext.addSimple(texto['texto'], VI.createByString('espessura'), NB)
    pedacos = [letras.bodies.item(i) for i in range(letras.bodies.count)]
    caixas = [(b.boundingBox.minPoint.x * 10, b.boundingBox.minPoint.y * 10,
               b.boundingBox.maxPoint.x * 10, b.boundingBox.maxPoint.y * 10) for b in pedacos]
    y_alto = max(c[3] for c in caixas)
    mais_baixo = min(c[1] for c in caixas)
    # linha de base: o pé mais alto entre os pedaços que descem até perto do mais baixo
    # (o descendente do g fica abaixo; pingo, acento e hífen ficam bem acima)
    base = max(c[1] for c in caixas if c[1] <= mais_baixo + 0.3 * alt)
    y_topo = base + SOBREPOSICAO
    y_pe = min(mais_baixo, y_topo - SOBREPOSICAO - BARRA)
    x0 = min(c[0] for c in caixas) - BARRA_SOBRA
    x1 = max(c[2] for c in caixas) + BARRA_SOBRA

    # 2. barra, palitos e letras num corpo só
    skb = root.sketches.add(root.xYConstructionPlane)
    skb.sketchCurves.sketchLines.addTwoPointRectangle(P(cm(x0), cm(y_pe), 0),
                                                       P(cm(x1), cm(y_topo), 0))
    estrutura = ext.addSimple(skb.profiles.item(0), VI.createByString('espessura'),
                              NB).bodies.item(0)
    estrutura.name = 'slot1_estrutura'
    if MODO == 'bolo':
        largura = x1 - x0
        for k in range(PALITOS):
            xc = x0 + largura * (k + 0.5) / PALITOS
            w = PALITO[0] / 2
            pontos = [(xc - w, y_pe), (xc + w, y_pe), (xc + w, y_pe - PALITO[1] + ponta),
                      (xc, y_pe - PALITO[1]), (xc - w, y_pe - PALITO[1] + ponta)]
            skp = root.sketches.add(root.xYConstructionPlane)
            linhas = skp.sketchCurves.sketchLines
            for (xa, ya), (xb, yb) in zip(pontos, pontos[1:] + pontos[:1], strict=True):
                linhas.addByTwoPoints(P(cm(xa), cm(ya), 0), P(cm(xb), cm(yb), 0))
            pi = ext.createInput(skp.profiles.item(0), JOIN)
            pi.setDistanceExtent(False, VI.createByString('espessura'))
            pi.participantBodies = [estrutura]
            ext.add(pi)
    if COR_FACE:
        # com face, a letra fica sob a face e só a barra leva acabamento: arredonda a barra
        # sozinha (contorno fechado) antes de somar as letras; depois, o fillet que pára no
        # pé da letra falha no Fusion
        kit.acabamento_topo(estrutura, ACABAMENTO_TOPO, ACABAMENTO_MM, None, espessura)
    ferramentas = adsk.core.ObjectCollection.create()
    for b in pedacos:
        ferramentas.add(b)
    ci = root.features.combineFeatures.createInput(estrutura, ferramentas)
    ci.operation = JOIN
    root.features.combineFeatures.add(ci)
    soltos = sum(1 for i in range(root.bRepBodies.count)
                 if root.bRepBodies.item(i) != estrutura) + estrutura.lumps.count - 1
    if soltos:
        raise RuntimeError(f'{soltos} pedaço(s) do texto não tocam a barra (pingo do i, acento, '
                           'hífen) e cairiam soltos: use maiúsculas sem acento ou troque a letra')
    kit.chanfro_base(estrutura, CHANFRO_BASE, espessura)
    kit.colorir(estrutura, COR_BASE)

    # 3. acabamento de cima: sem face, no contorno todo; com face, no topo da face
    face = []
    if not COR_FACE:
        kit.acabamento_topo(estrutura, ACABAMENTO_TOPO, ACABAMENTO_MM, None, espessura)
    else:
        sk2 = root.sketches.add(kit.plano_em(root, 'espessura'))
        face_txt = kit.texto_que_cabe(sk2, TEXTO, area, FONTE, TEXTO_PROP_MAX)
        if abs(face_txt['altura_mm'] - alt) > 1e-6:
            raise RuntimeError('a face saiu de outro tamanho que as letras')
        faces = ext.addSimple(face_txt['texto'], VI.createByString('relevo'), NB)
        for i in range(faces.bodies.count):
            b = faces.bodies.item(i)
            b.name = f'slot2_face_{i + 1}'
            kit.acabamento_topo(b, ACABAMENTO_TOPO, ACABAMENTO_MM, None, RELEVO_CAMADAS * CAMADA)
            kit.colorir(b, COR_FACE)
            face.append(b)

    # 4. pés com rasgo, deitados ao lado (MODO 'mesa')
    if MODO == 'mesa':
        up.add('pe', VI.createByString(f'{PE_CAMADAS} * camada'), 'mm', 'pé')
        up.add('rasgo', VI.createByString(f'{RASGO_CAMADAS} * camada'), 'mm', 'rasgo do pé')
        up.add('folga', VI.createByString(f'{FOLGA} mm'), 'mm', 'encaixe')
        y_pes = y_pe - VAO - PE[1] / 2
        topo_pe = kit.plano_em(root, 'pe')
        for i, x in enumerate((x0 + (x1 - x0) / 4, x1 - (x1 - x0) / 4)):
            skp = root.sketches.add(root.xYConstructionPlane)
            skp.sketchCurves.sketchLines.addCenterPointRectangle(
                P(cm(x), cm(y_pes), 0), P(cm(x + PE[0] / 2), cm(y_pes + PE[1] / 2), 0))
            pe = ext.addSimple(skp.profiles.item(0), VI.createByString('pe'), NB).bodies.item(0)
            pe.name = f'slot1_pe_{i + 1}'
            skr = root.sketches.add(topo_pe)
            skr.sketchCurves.sketchLines.addCenterPointRectangle(
                P(cm(x), cm(y_pes), 0), P(cm(x + PE[0] / 2 + 1), cm(y_pes + rasgo / 2), 0))
            ri = ext.createInput(skr.profiles.item(0), CUT)
            ri.setDistanceExtent(False, VI.createByString('-rasgo'))
            ri.participantBodies = [pe]
            ext.add(ri)
            kit.chanfro_base(pe, CHANFRO_BASE, None)
            kit.acabamento_topo(pe, ACABAMENTO_TOPO, ACABAMENTO_MM, None, (PE[1] - rasgo) / 2)
            kit.colorir(pe, COR_BASE)

    app.activeViewport.fit()
    y_min = y_pe - (PALITO[1] if MODO == 'bolo' else VAO + PE[1])
    print(json.dumps(dict(peca='letreiro_pe', modo=MODO, texto_mm=round(alt, 2),
                          bbox_texto_mm=texto['bbox_mm'], folga_texto_mm=texto['folga_mm'],
                          traco_texto_mm=texto['traco_mm'], aviso_texto=texto['aviso'],
                          contraste_texto=round(kit.contraste(COR_FACE, COR_BASE), 1)
                          if COR_FACE else None,
                          aviso_contraste=kit.aviso_contraste(COR_FACE, COR_BASE)
                          if COR_FACE else None,
                          barra_mm=[round(x1 - x0, 2), round(y_topo - y_pe, 2)],
                          rasgo_mm=round(rasgo, 2) if MODO == 'mesa' else None,
                          impressao='deitado, face para cima, sem suporte',
                          total_mm=[round(x1 - x0, 2), round(y_alto - y_min, 2),
                                    round(max(ESPESSURA_CAMADAS + bool(COR_FACE) * RELEVO_CAMADAS,
                                              PE_CAMADAS if MODO == 'mesa' else 0) * CAMADA, 2)],
                          slots={1: COR_BASE, 2: COR_FACE} if COR_FACE else {1: COR_BASE}),
                     ensure_ascii=False))
