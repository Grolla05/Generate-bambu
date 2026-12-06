"""Caixa com tampa de encaixe: dois corpos lado a lado na mesa, uma cor por padrão.

slot1 = caixa (extrusão + shell aberto em cima) e tampa (placa + aba que entra na
caixa com `folga`). Com COR_TAMPA diferente, a tampa vai para o slot2 e o JSON
avisa o custo: as duas peças dividem as mesmas alturas, então toda camada da tampa
(TAMPA_CAMADAS + ABA_CAMADAS, ~67) troca de filamento por região. Para duas cores
sem esse custo, imprima caixa e tampa em placas separadas. A tampa sai deitada, com
a aba para cima: vire-a depois de impressa. A ponta da aba tem chanfro de entrada e a
tampa sai LABIO maior que a caixa; TRAVA ('snap' ou 'ima') e DEDEIRA são opcionais e
`medidas_tampa()` confere as medidas sem o Fusion. Mude só o bloco de parâmetros e rode
o arquivo inteiro com fusion_mcp_execute (featureType "script"), com HELPERS
apontando para a pasta helpers/ da skill. Cantos arredondados: fillet vertical de
RAIO_CANTO por fora antes do shell (o canto de dentro sai com RAIO_CANTO - parede),
RAIO_FUNDO no fundo de dentro, e a aba da tampa com o raio de dentro menos a `folga`.
"""
import importlib
import json
import math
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
CHANFRO_ABA = 0.8      # entrada na ponta da aba (0,6 a 1 mm), só por fora; 0 desliga
LABIO = 0.5            # tampa maior que a caixa, por lado: esconde a linha da folga; 0 desliga
TRAVA = 'nenhuma'      # 'nenhuma', 'snap' (ressalto na aba, rebaixo na parede) ou 'ima'
RESSALTO = 0.35        # snap: quanto sai da aba (0,3 a 0,4 mm); prende RESSALTO - FOLGA
IMA = '6x3'            # ima: tamanho da tabela IMAS do kit, um em cada canto
DEDEIRA = False        # rebaixo em arco no meio das paredes compridas para levantar a tampa
# ----------------------------------------------------------------------------

HELPERS = r'<pasta da skill>/helpers'   # o agente troca pela pasta real da skill
CAMADA = 0.12
TRAVAS = ('nenhuma', 'snap', 'ima')
RESSALTO_CAMADAS = 10    # altura do ressalto do snap, flancos de 45° (sem balanço)
RESSALTO_INICIO = 30     # camadas da placa da tampa até o ressalto; a ponta fica livre
FOLGA_Z_CAMADAS = 2      # folga do rebaixo em cima e embaixo do ressalto (0,24 mm)
RESSALTO_PROP = 0.5      # ressalto no meio de cada lado: o canto da aba não flexiona
FOLGA_PONTA_CAMADAS = 1  # entre a ponta da aba e o pilar do ímã, montada
DEDEIRA_RAIO = 10.0      # arco da dedeira (corte cilíndrico atravessando a parede)
DEDEIRA_FUNDO = 2.5      # quanto a dedeira desce da boca da caixa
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


def _mm(camadas):
    return round(camadas * CAMADA, 2)


def medidas_tampa(kit):
    """Medidas do encaixe (aba, lábio, trava, dedeira), sem Fusion: confere e devolve dict.

    Distâncias em mm a partir da face interna da parede da caixa (`recuo`), alturas
    em camadas. Montada, o ponto da aba a `s` camadas da placa fica na camada
    ALTURA_CAMADAS - s da caixa. Para com ValueError no que não imprime ou não encaixa.
    """
    parede = PAREDE_CAMADAS * CAMADA
    if ABA_CAMADAS >= ALTURA_CAMADAS - PAREDE_CAMADAS:
        raise ValueError('a aba é mais alta que o vão interno da caixa')
    if CHANFRO_ABA and not 0.6 <= CHANFRO_ABA <= 1.0:
        raise ValueError(f'CHANFRO_ABA de {CHANFRO_ABA} mm fora de 0,6 a 1 mm (0 desliga)')
    if CHANFRO_ABA > ABA_PAREDE - 0.4:
        raise ValueError(f'CHANFRO_ABA de {CHANFRO_ABA} mm deixa menos de 0,4 mm de ponta '
                         f'na aba de {ABA_PAREDE} mm')
    if not 0 <= LABIO <= 1.0:
        raise ValueError(f'LABIO de {LABIO} mm fora de 0 a 1 mm')
    if TRAVA not in TRAVAS:
        raise ValueError(f'TRAVA {TRAVA!r}: use {", ".join(TRAVAS)}')
    m = dict(trava=TRAVA, chanfro_aba=CHANFRO_ABA, labio=LABIO,
             tampa_mm=[round(COMPRIMENTO + 2 * LABIO, 2), round(LARGURA + 2 * LABIO, 2)],
             interno_mm=[round(COMPRIMENTO - 2 * parede, 2), round(LARGURA - 2 * parede, 2)])

    if TRAVA == 'snap':
        if not 0.3 <= RESSALTO <= 0.4:
            raise ValueError(f'RESSALTO de {RESSALTO} mm fora de 0,3 a 0,4 mm')
        prende = round(RESSALTO - FOLGA, 2)
        if prende < 0.1:
            raise ValueError(f'RESSALTO de {RESSALTO} mm mal passa a folga de {FOLGA} mm: a '
                             'trava não prende (precisa de 0,1 mm a mais)')
        if parede - RESSALTO < 0.8:
            raise ValueError(f'rebaixo de {RESSALTO} mm deixa menos de 0,8 mm de parede')
        s0, s1 = RESSALTO_INICIO, RESSALTO_INICIO + RESSALTO_CAMADAS
        if _mm(s1) > ABA_CAMADAS * CAMADA - CHANFRO_ABA - 2 * CAMADA:
            raise ValueError('o ressalto invade o chanfro da ponta da aba: '
                             'diminua RESSALTO_INICIO ou aumente ABA_CAMADAS')
        if _mm(RESSALTO_CAMADAS) < 2 * RESSALTO + 2 * CAMADA:
            raise ValueError('ressalto baixo demais para os dois flancos de 45°')
        g0 = ALTURA_CAMADAS - s1 - FOLGA_Z_CAMADAS
        g1 = ALTURA_CAMADAS - s0 + FOLGA_Z_CAMADAS
        m['snap'] = dict(
            ressalto_mm=RESSALTO, prende_mm=prende, rebaixo_mm=RESSALTO,
            folga_rebaixo_mm=round(RESSALTO - prende, 2),
            ressalto_camadas=[s0, s1], rebaixo_camadas=[g0, g1],
            comprimento_mm=[round(RESSALTO_PROP * (m['interno_mm'][0] - 2 * FOLGA), 1),
                            round(RESSALTO_PROP * (m['interno_mm'][1] - 2 * FOLGA), 1)])

    if TRAVA == 'ima':
        if IMA not in kit.IMAS:
            raise ValueError(f'IMA {IMA!r} fora da tabela {sorted(kit.IMAS)}')
        r = round(kit.IMAS[IMA][0] / 2 + kit.FOLGA_INSERTO, 3)
        centro = round(FOLGA + 0.8 + r, 2)            # 0,8 mm de pele até a face da aba
        lado = math.ceil((centro + r + 1.2) * 2) / 2  # pilar e bloco quadrados no canto
        # canto arredondado (#63): o quadrado do pilar e o do bloco precisam cair dentro
        # da parede e da aba, senão a quina sai para fora do canto
        if RAIO_CANTO and (math.sqrt(2) * (RAIO_CANTO - parede) > RAIO_CANTO or math.sqrt(2) * (
                RAIO_CANTO - parede - (FOLGA + ABA_PAREDE - 0.4)) > RAIO_CANTO - parede - FOLGA):
            raise ValueError(f'RAIO_CANTO de {RAIO_CANTO} mm grande demais para os pilares do ímã')
        if 2 * lado + 10 > min(m['interno_mm']):
            raise ValueError(f'pilares de {lado} mm não cabem na caixa de {m["interno_mm"]} mm')
        pilar = ALTURA_CAMADAS - ABA_CAMADAS - FOLGA_PONTA_CAMADAS - PAREDE_CAMADAS
        tampa = TAMPA_CAMADAS + ABA_CAMADAS
        prof = kit.medidas_ima(IMA, _mm(pilar), 'topo')['profundidade_camadas']
        piso_pilar = pilar - prof - kit.PELE_MIN_CAMADAS
        piso_tampa = tampa - prof - kit.PELE_MIN_CAMADAS
        caixa = kit.medidas_ima(IMA, _mm(pilar), 'embutido', piso_pilar, base_mm=parede)
        tampa_m = kit.medidas_ima(IMA, _mm(tampa), 'embutido', piso_tampa)
        m['ima'] = dict(
            ima=IMA, centro_mm=centro, lado_mm=lado, pilar_camadas=pilar,
            piso_pilar=piso_pilar, piso_tampa=piso_tampa,
            distancia_mm=round(2 * kit.PELE_MIN_CAMADAS * CAMADA
                               + FOLGA_PONTA_CAMADAS * CAMADA, 2),
            pausas=sorted([tampa_m['pausa_camada'], caixa['pausa_camada']]),
            mensagens=[f'tampa: {tampa_m["mensagem"]}', f'caixa: {caixa["mensagem"]}',
                       'a tampa vira na montagem: os ímãs dela vão com o polo OPOSTO ao '
                       'dos da caixa para cima'])

    if DEDEIRA:
        if DEDEIRA_FUNDO >= DEDEIRA_RAIO:
            raise ValueError('DEDEIRA_FUNDO precisa ser menor que DEDEIRA_RAIO')
        largura = round(2 * math.sqrt(DEDEIRA_RAIO ** 2 - (DEDEIRA_RAIO - DEDEIRA_FUNDO) ** 2), 1)
        livre = COMPRIMENTO - 2 * parede - 2 * m.get('ima', {}).get('lado_mm', 0)
        if largura > livre - 4:
            raise ValueError(f'dedeira de {largura} mm não cabe na parede de {livre} mm livres')
        if 'snap' in m:
            topo_rebaixo = _mm(ALTURA_CAMADAS - m['snap']['rebaixo_camadas'][1])
            if DEDEIRA_FUNDO > topo_rebaixo - 2 * CAMADA:
                raise ValueError(f'dedeira de {DEDEIRA_FUNDO} mm encosta no rebaixo do snap, '
                                 f'{topo_rebaixo} mm abaixo da boca')
        m['dedeira'] = dict(largura_mm=largura, fundo_mm=DEDEIRA_FUNDO, raio_mm=DEDEIRA_RAIO)
    return m


def _prisma(root, kit, eixo, xc, dist, sinal, z0, z1, u, comprimento, corpo, op):
    """Faixa de seção trapezoidal (flancos de 45°) ao longo de um lado reto: ressalto
    (JOIN, na aba) ou rebaixo (CUT, na parede). `dist` é a distância do centro até a
    face, `u` quanto a faixa sai dela, `sinal` o lado (+1/-1). `eixo` 'y': lado em
    y = ±dist, faixa ao longo de x; 'x': lado em x = xc ± dist, ao longo de y.
    """
    cm, VI = kit.cm, adsk.core.ValueInput
    if eixo == 'y':
        if abs(xc) < 1e-9:
            plano = root.yZConstructionPlane
        else:
            pi = root.constructionPlanes.createInput()
            pi.setByOffset(root.yZConstructionPlane, VI.createByString(f'{xc} mm'))
            plano = root.constructionPlanes.add(pi)
    else:
        plano = root.xZConstructionPlane
    sk = root.sketches.add(plano)

    def P(t, z):
        x, y = (xc, sinal * t) if eixo == 'y' else (xc + sinal * t, 0)
        return sk.modelToSketchSpace(adsk.core.Point3D.create(cm(x), cm(y), cm(z)))

    pts = [P(dist - 0.2, z0), P(dist, z0), P(dist + u, z0 + u), P(dist + u, z1 - u),
           P(dist, z1), P(dist - 0.2, z1)]
    linhas = sk.sketchCurves.sketchLines
    for a, b in zip(pts, pts[1:] + pts[:1], strict=True):
        linhas.addByTwoPoints(a, b)
    ei = root.features.extrudeFeatures.createInput(sk.profiles.item(0), op)
    ei.setSymmetricExtent(VI.createByString(f'{comprimento} mm'), True)
    ei.participantBodies = [corpo]
    return root.features.extrudeFeatures.add(ei)


def _cantos(sk, kit, xc, hx, hy, dentro, fora):
    """Quatro quadrados nos cantos, de `fora` a `dentro` mm da face interna da parede."""
    cm, P = kit.cm, adsk.core.Point3D.create
    for sx in (-1, 1):
        for sy in (-1, 1):
            sk.sketchCurves.sketchLines.addTwoPointRectangle(
                P(cm(xc + sx * (hx - fora)), cm(sy * (hy - fora)), 0),
                P(cm(xc + sx * (hx - dentro)), cm(sy * (hy - dentro)), 0))


def run(context):
    parede = PAREDE_CAMADAS * CAMADA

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
    m = medidas_tampa(kit)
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
    hx, hy = COMPRIMENTO / 2 - parede, LARGURA / 2 - parede   # face interna da parede
    altura_mm = ALTURA_CAMADAS * CAMADA
    if TRAVA == 'ima':
        # pilares nos cantos, do fundo até uma camada abaixo da ponta da aba montada
        mi = m['ima']
        skp = root.sketches.add(kit.plano_em(root, 'parede'))
        _cantos(skp, kit, 0, hx, hy, mi['lado_mm'], 0)
        perfis = adsk.core.ObjectCollection.create()
        for i in range(skp.profiles.count):
            perfis.add(skp.profiles.item(i))
        pilares = ext.addSimple(perfis, VI.createByString(f'{mi["pilar_camadas"]} * camada'), NB)
        ferramentas = adsk.core.ObjectCollection.create()
        for pilar in pilares.bodies:
            c = pilar.boundingBox
            sx = 1 if c.maxPoint.x + c.minPoint.x > 0 else -1
            sy = 1 if c.maxPoint.y + c.minPoint.y > 0 else -1
            kit.bolsao_ima(pilar, sx * (hx - mi['centro_mm']), sy * (hy - mi['centro_mm']), IMA,
                           'embutido', mi['piso_pilar'])
            ferramentas.add(pilar)
        ci = root.features.combineFeatures.createInput(caixa, ferramentas)
        ci.operation = JOIN
        root.features.combineFeatures.add(ci)
    if TRAVA == 'snap':
        sn = m['snap']
        g0, g1 = (_mm(k) for k in sn['rebaixo_camadas'])
        for s in (-1, 1):
            _prisma(root, kit, 'y', 0, hy, s, g0, g1, RESSALTO, sn['comprimento_mm'][0] + 2,
                    caixa, CUT)
            _prisma(root, kit, 'x', 0, hx, s, g0, g1, RESSALTO, sn['comprimento_mm'][1] + 2,
                    caixa, CUT)
    if DEDEIRA:
        # arco atravessando as duas paredes compridas no meio; fundo DEDEIRA_FUNDO abaixo da boca
        skd = root.sketches.add(root.xZConstructionPlane)
        centro = skd.modelToSketchSpace(P(0, 0, cm(altura_mm + DEDEIRA_RAIO - DEDEIRA_FUNDO)))
        skd.sketchCurves.sketchCircles.addByCenterRadius(centro, cm(DEDEIRA_RAIO))
        di = ext.createInput(skd.profiles.item(0), CUT)
        di.setSymmetricExtent(VI.createByString(f'{LARGURA + 2} mm'), True)
        di.participantBodies = [caixa]
        ext.add(di)
    kit.colorir(caixa, COR_CAIXA)

    # tampa, ao lado da caixa em x; LABIO a mais por lado cobre a linha da folga
    cx = COMPRIMENTO + VAO
    sk2 = root.sketches.add(root.xYConstructionPlane)
    sk2.sketchCurves.sketchLines.addCenterPointRectangle(
        P(cm(cx), 0, 0), P(cm(cx + COMPRIMENTO / 2 + LABIO), cm(LARGURA / 2 + LABIO), 0))
    tampa = ext.addSimple(sk2.profiles.item(0), VI.createByString('tampa'), NB).bodies.item(0)
    tampa.name = f'slot{slot_tampa}_tampa'
    # mesmo canto de fora da caixa, mais o LABIO: a sobra fica igual também no canto
    kit.fillet_cantos(tampa, RAIO_CANTO + LABIO if RAIO_CANTO else 0)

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
    tampa_mm = TAMPA_CAMADAS * CAMADA
    if TRAVA == 'ima':
        # blocos nos cantos de dentro da aba, da altura dela, com o ímã embutido
        mi = m['ima']
        skb = root.sketches.add(kit.plano_em(root, 'tampa'))
        _cantos(skb, kit, cx, hx, hy, mi['lado_mm'], FOLGA + ABA_PAREDE - 0.4)
        perfis = adsk.core.ObjectCollection.create()
        for i in range(skb.profiles.count):
            perfis.add(skb.profiles.item(i))
        bi = ext.createInput(perfis, JOIN)
        bi.setDistanceExtent(False, VI.createByString('aba'))
        bi.participantBodies = [tampa]
        ext.add(bi)
    # entrada da aba: chanfro só no contorno de fora da ponta (em cima na impressão)
    z_ponta = max(f.centroid.z for f in tampa.faces)
    ponta = [ed for f in tampa.faces if abs(f.centroid.z - z_ponta) < 1e-6
             for lp in f.loops if lp.isOuter for ed in lp.edges]
    kit.chanfro_arestas(tampa, ponta, CHANFRO_ABA)
    if TRAVA == 'snap':
        sn = m['snap']
        z0, z1 = (tampa_mm + _mm(k) for k in sn['ressalto_camadas'])
        for s in (-1, 1):
            _prisma(root, kit, 'y', cx, meia_l, s, z0, z1, RESSALTO, sn['comprimento_mm'][0],
                    tampa, JOIN)
            _prisma(root, kit, 'x', cx, meia_c, s, z0, z1, RESSALTO, sn['comprimento_mm'][1],
                    tampa, JOIN)
    if TRAVA == 'ima':
        for sx in (-1, 1):
            for sy in (-1, 1):
                kit.bolsao_ima(tampa, cx + sx * (hx - mi['centro_mm']),
                               sy * (hy - mi['centro_mm']), IMA, 'embutido', mi['piso_tampa'])
    # a face de baixo da tampa é a de cima depois de montada: a mais vista
    kit.chanfro_base(tampa, CHANFRO_BASE, TAMPA_CAMADAS * CAMADA)
    kit.colorir(tampa, cor_tampa)

    app.activeViewport.fit()
    encaixe = {k: v for k, v in m.items() if k not in ('tampa_mm', 'interno_mm')}
    print(json.dumps(dict(peca='caixa_tampa',
                          caixa_mm=[COMPRIMENTO, LARGURA, round(ALTURA_CAMADAS * CAMADA, 2)],
                          tampa_mm=m['tampa_mm'],
                          aba_mm=[round(2 * meia_c, 2), round(2 * meia_l, 2)],
                          raio_canto_mm=dict(fora=RAIO_CANTO, dentro=round(raio_dentro, 2),
                                             aba=round(raio_aba, 2), fundo=RAIO_FUNDO),
                          total_mm=[round(2 * COMPRIMENTO + VAO + LABIO, 2),
                                    round(LARGURA + 2 * LABIO, 2),
                                    round(ALTURA_CAMADAS * CAMADA, 2)],
                          encaixe=encaixe,
                          pausas=m.get('ima', {}).get('pausas', []),
                          camadas_com_troca=camadas_com_troca, aviso=aviso,
                          slots={1: COR_CAIXA, slot_tampa: cor_tampa}), ensure_ascii=False))
