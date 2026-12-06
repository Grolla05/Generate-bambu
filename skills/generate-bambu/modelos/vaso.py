"""Vaso: revolução do perfil da parede, uma cor.

slot1 = vaso. Mude só o bloco de parâmetros e rode o arquivo inteiro com
fusion_mcp_execute (featureType "script"), com HELPERS apontando para a pasta
helpers/ da skill. O perfil fica no plano XZ, onde o Y do sketch é o −Z do
mundo: por isso as alturas entram negativas no sketch.

Perfil: pé recuado (anel de apoio de PE_CAMADAS de altura, PE_RECUO para dentro
do corpo, com degrau a 45°), parede reta até a boca, boca arredondada (meia-cana
com meia parede de raio), canto piso/parede em arco e furo de drenagem opcional
no centro do piso. Trecho do perfil inclinado mais de 45° da vertical pede
suporte, e o script recusa.

Textura (TEXTURA) no corpo, entre o pé e a boca: 'nervuras' em relevo ou 'canais'
cortados, em padrão circular, ou 'facetado' (polígono de FACETAS lados por fora, que
só soma plástico). Canal não deixa a parede abaixo de 0,8 mm; o kit recusa.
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
RAIO_BASE = 30.0       # raio externo do corpo, logo acima do pé
RAIO_TOPO = 40.0       # raio externo na boca
PAREDE = 1.6           # espessura horizontal (4 linhas de 0,4)
PISO_CAMADAS = 10      # 10 x 0,12 = 1,20 mm
PE_CAMADAS = 25        # anel de apoio: 25 x 0,12 = 3,00 mm de altura
PE_RECUO = 1.0         # quanto o pé entra em relação ao corpo; 0 desliga o pé
RAIO_CANTO = 1.5       # arco no canto interno piso/parede; encolhe se não couber
DRENO_MM = 0.0         # diâmetro do furo de drenagem no piso; 0 desliga
COR = '#c0392b'
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
TEXTURA = 'lisa'       # 'lisa', 'nervuras' (relevo), 'canais' (corte) ou 'facetado'
NERVURAS = 24          # nervuras ou canais ao redor (até kit.INSTANCIAS_MAX)
NERVURA_LARGURA = 2.0  # largura de cada nervura ou canal, 0,8 no mínimo
NERVURA_PROF = 0.6     # quanto sai da parede, ou entra nela: canal deixa >= 0,8 mm
FACETAS = 8            # lados do facetado, de 5 a 36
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


def arco_no_canto(c, u1, u2, raio):
    """Arco de `raio` no canto `c` entre as direções unitárias `u1` e `u2`.

    Devolve (tangência em u1, meio do arco, tangência em u2) e a distância do
    canto até as tangências, tudo em mm no plano (raio, altura).
    """
    theta = math.acos(max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1])))
    t = raio / math.tan(theta / 2)
    bx, by = u1[0] + u2[0], u1[1] + u2[1]
    nb = math.hypot(bx, by)
    bx, by = bx / nb, by / nb
    d = raio / math.sin(theta / 2)
    meio = (c[0] + bx * (d - raio), c[1] + by * (d - raio))
    return ((c[0] + u1[0] * t, c[1] + u1[1] * t), meio,
            (c[0] + u2[0] * t, c[1] + u2[1] * t)), t


def run(context):
    altura = ALTURA_CAMADAS * CAMADA
    piso = PISO_CAMADAS * CAMADA
    if PAREDE < 0.8:
        raise RuntimeError('PAREDE abaixo de 0,8 mm não imprime com bico de 0,4')
    if DRENO_MM < 0 or PE_RECUO < 0 or RAIO_CANTO < 0:
        raise RuntimeError('DRENO_MM, PE_RECUO e RAIO_CANTO não podem ser negativos')

    # parede externa de baixo para cima, (raio, altura) em mm; no sketch vira (x, -z)
    if PE_RECUO > 0:
        pe = PE_CAMADAS * CAMADA
        if pe <= piso:
            raise RuntimeError('PE_CAMADAS precisa passar de PISO_CAMADAS: o anel de apoio '
                               'fica acima do piso')
        r_pe = RAIO_BASE - PE_RECUO
        # anel reto e degrau a 45° até o corpo, sem balanço além do limite
        externa = [(r_pe, 0.0), (r_pe, pe), (RAIO_BASE, pe + PE_RECUO)]
    else:
        pe = 0.0
        externa = [(RAIO_BASE, 0.0)]
    z_corpo = externa[-1][1]
    if altura - z_corpo < 10:
        raise RuntimeError('vaso baixo demais para o pé: aumente ALTURA_CAMADAS')

    def r_ext(z):
        return RAIO_BASE + (RAIO_TOPO - RAIO_BASE) * (z - z_corpo) / (altura - z_corpo)

    # boca em meia-cana: a parede para meia parede abaixo do topo e fecha num arco
    z_boca = altura - PAREDE / 2
    externa.append((r_ext(z_boca), z_boca))
    r_piso = r_pe if PE_RECUO > 0 else r_ext(piso)
    interna = [(r_piso - PAREDE, piso)] + [(r - PAREDE, z) for r, z in externa[1:]]

    # inclinação de cada trecho, não só entre pé e boca
    inclinacao = 0.0
    for nome, linha in (('externo', externa), ('interno', interna)):
        for (ra, za), (rb, zb) in zip(linha, linha[1:], strict=False):
            ang = math.degrees(math.atan2(abs(rb - ra), zb - za))
            if ang > 45 + 1e-6:
                raise RuntimeError(f'trecho {nome} de z {za:.1f} a {zb:.1f} mm a {ang:.0f}° da '
                                   'vertical pede suporte; aproxime RAIO_BASE de RAIO_TOPO '
                                   'ou aumente a altura')
            inclinacao = max(inclinacao, ang)
    corpo = math.degrees(math.atan2(abs(RAIO_TOPO - RAIO_BASE), altura - z_corpo))

    # canto piso/parede em arco, encolhido até caber nos dois trechos vizinhos
    r0 = DRENO_MM / 2
    c = interna[0]
    w = (interna[1][0] - c[0], interna[1][1] - c[1])
    lw = math.hypot(*w)
    u_piso, u_parede = (-1.0, 0.0), (w[0] / lw, w[1] / lw)
    cabe = 0.9 * min(lw, c[0] - r0)
    canto = RAIO_CANTO
    _, t = arco_no_canto(c, u_piso, u_parede, max(canto, 1e-6))
    if t > cabe:
        canto *= cabe / t
    if canto < 0.3:
        canto = 0.0
    (t_piso, meio, t_parede), t = arco_no_canto(c, u_piso, u_parede, max(canto, 1e-6))
    if r0 and c[0] - t - r0 < 2:
        raise RuntimeError(f'dreno de {DRENO_MM} mm não deixa piso: diminua DRENO_MM')

    kit = carregar_kit()
    cm = kit.cm
    # textura no corpo: do pé (mais 1 mm) até uma parede abaixo da boca arredondada
    if TEXTURA not in kit.TEXTURAS_VASO:
        raise RuntimeError(f'TEXTURA {TEXTURA!r}: use uma de {kit.TEXTURAS_VASO}')
    z_t0, z_t1 = z_corpo + 1.0, z_boca - PAREDE
    textura = dict(tipo=TEXTURA)
    if TEXTURA in ('nervuras', 'canais'):
        modo = 'relevo' if TEXTURA == 'nervuras' else 'canal'
        textura.update(kit.medidas_nervuras(NERVURAS, NERVURA_LARGURA, NERVURA_PROF,
                                            min(r_ext(z_t0), r_ext(z_t1)), PAREDE, modo))
        secao = kit.perfil_nervura(r_ext(z_t0), z_t0, r_ext(z_t1), z_t1, NERVURA_PROF, modo,
                                   textura['sobreposicao_mm'])
    elif TEXTURA == 'facetado':
        textura.update(kit.secoes_facetado(r_ext(z_corpo), z_corpo, r_ext(z_t1), z_t1,
                                           FACETAS, PAREDE))
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create

    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('altura', VI.createByString(f'{ALTURA_CAMADAS} * camada'), 'mm', 'vaso')
    up.add('piso', VI.createByString(f'{PISO_CAMADAS} * camada'), 'mm', 'fundo')
    up.add('pe', VI.createByString(f'{PE_CAMADAS} * camada'), 'mm', 'anel de apoio')

    sk = root.sketches.add(root.xZConstructionPlane)
    L = sk.sketchCurves.sketchLines
    A = sk.sketchCurves.sketchArcs

    def p(rz):
        return P(cm(rz[0]), cm(-rz[1]), 0)

    def linhas(pontos):
        for a, b in zip(pontos, pontos[1:], strict=False):
            L.addByTwoPoints(p(a), p(b))

    linhas([(r0, 0.0)] + externa)
    p_int = interna[-1]
    A.addByThreePoints(p(externa[-1]), p((externa[-1][0] - PAREDE / 2, altura)), p(p_int))
    descida = list(reversed(interna[1:]))
    if canto:
        linhas(descida + [t_parede])
        A.addByThreePoints(p(t_parede), p(meio), p(t_piso))
        linhas([t_piso, (r0, piso), (r0, 0.0)])
    else:
        linhas(descida + [c, (r0, piso), (r0, 0.0)])
    eixo = L.addByTwoPoints(P(0, 0, 0), P(0, cm(-altura), 0))
    eixo.isConstruction = True

    rv = root.features.revolveFeatures
    ri = rv.createInput(sk.profiles.item(0), eixo,
                        adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    ri.setAngleExtent(False, VI.createByString('360 deg'))
    vaso = rv.add(ri).bodies.item(0)
    vaso.name = 'slot1_vaso'
    kit.chanfro_base(vaso, CHANFRO_BASE, piso)
    if TEXTURA in ('nervuras', 'canais'):
        kit.nervuras(vaso, secao, NERVURAS, NERVURA_LARGURA, textura['modo'])
    elif TEXTURA == 'facetado':
        kit.facetado(vaso, textura['secoes'], FACETAS, textura['nucleo'])
    kit.colorir(vaso, COR)

    bb = vaso.boundingBox
    z0, z1 = bb.minPoint.z * 10, bb.maxPoint.z * 10
    if abs(z0) > 1e-3 or abs(z1 - altura) > 1e-3:
        raise RuntimeError(f'vaso de z {z0:.2f} a {z1:.2f} mm: o perfil saiu invertido')
    largura = round((bb.maxPoint.x - bb.minPoint.x) * 10, 2)

    app.activeViewport.fit()
    print(json.dumps(dict(peca='vaso', inclinacao_graus=round(corpo, 1),
                          inclinacao_max_graus=round(inclinacao, 1),
                          pe_mm=dict(altura=round(pe, 2), recuo=PE_RECUO),
                          canto_mm=round(canto, 2), boca_raio_mm=PAREDE / 2,
                          dreno_mm=DRENO_MM, textura=textura,
                          total_mm=[largura, largura, round(altura, 2)],
                          slots={1: COR}), ensure_ascii=False))
