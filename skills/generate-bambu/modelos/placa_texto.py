"""Placa com texto: letreiro retangular com moldura e texto em relevo.

slot1 = placa, slot2 = moldura, texto em slot2 se tiver a cor da moldura,
senão em slot3 (um slot = uma cor). Mude só o bloco de parâmetros e rode o
arquivo inteiro com fusion_mcp_execute (featureType "script"), com HELPERS
apontando para a pasta helpers/ da skill. O texto encolhe até caber dentro da
moldura — a caixa do setAsMultiLine não limita a largura. Duas linhas só com
'\\n' explícito no TEXTO ('Felipe & Ana\\n12.12.2026'): o conjunto é medido e
centrado como um bloco. CONTORNO_MM liga o contorno escuro por baixo do texto
(texto claro em base clara), num slot da cor COR_CONTORNO.
"""
import importlib
import json
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
TEXTO = 'Bem-vindo'    # '\n' quebra a linha: 'Felipe & Ana\n12.12.2026'
LARGURA = 150.0
ALTURA = 50.0
RAIO_CANTO = 5.0
MOLDURA = 3.0          # largura da moldura em relevo
RECUO = 2.0            # distância da moldura até a beira da placa
MARGEM = 4.0           # folga entre moldura e texto
BASE_CAMADAS = 25      # 25 x 0,12 = 3,00 mm
RELEVO_CAMADAS = 7     # 7 x 0,12 = 0,84 mm
FONTE = 'Arial Black'    # outras testadas: kit.FONTES_ESTILO (arredondada, condensada...)
ESPACAMENTO = 0.0        # % entre letras (characterSpacing): 5 a 15 abre nome curto
TEXTO_MIN_MM = 6.0
TEXTO_PROP_MAX = 0.6     # letra <= 60% da altura livre
COR_BASE = '#ffffff'
COR_MOLDURA = '#222222'
COR_TEXTO = '#222222'
CONTORNO_MM = 0.0      # contorno em volta do texto, 0,8 a 1,2 mm; 0 desliga
CONTORNO_CAMADAS = 3   # 3 x 0,12 = 0,36 mm de contorno por baixo do texto
COR_CONTORNO = '#222222'
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'fillet'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.8    # menor que RECUO: a moldura não fica sobre a curva
ESTILO_COR = 'relevo'  # 'relevo' (moldura e texto por cima) ou 'embutido' (rentes, liso)
EMBUTIDO_CAMADAS = 4   # 4 x 0,12 = 0,48 mm de cor embutida (3 a 5)
FACE_NA_MESA = False   # True: face decorada na mesa (placa texturizada), cor embutida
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
    estilo = kit.estilo_da_face(ESTILO_COR, FACE_NA_MESA)   # na mesa, sempre embutido
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures

    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('base', VI.createByString(f'{BASE_CAMADAS} * camada'), 'mm', 'placa')
    up.add('relevo', VI.createByString(f'{RELEVO_CAMADAS} * camada'), 'mm', 'moldura e texto')
    up.add('contorno', VI.createByString(f'{CONTORNO_CAMADAS} * camada'), 'mm',
           'contorno do texto')

    def retangulo_arredondado(sk, meia_l, meia_a, raio):
        linhas = sk.sketchCurves.sketchLines.addCenterPointRectangle(
            P(0, 0, 0), P(cm(meia_l), cm(meia_a), 0))
        if raio > 0:
            for i in range(4):
                a, b = linhas.item(i), linhas.item((i + 1) % 4)
                sk.sketchCurves.sketchArcs.addFillet(
                    a, a.endSketchPoint.geometry, b, b.startSketchPoint.geometry, cm(raio))

    sk = root.sketches.add(root.xYConstructionPlane)
    retangulo_arredondado(sk, LARGURA / 2, ALTURA / 2, RAIO_CANTO)
    placa = ext.addSimple(sk.profiles.item(0), VI.createByString('base'), NB).bodies.item(0)
    placa.name = 'slot1_base'
    kit.chanfro_base(placa, CHANFRO_BASE, BASE_CAMADAS * CAMADA, FACE_NA_MESA, RECUO)
    kit.acabamento_topo(placa, ACABAMENTO_TOPO, ACABAMENTO_MM, RECUO, BASE_CAMADAS * CAMADA,
                        FACE_NA_MESA)
    kit.colorir(placa, COR_BASE)

    plano = kit.plano_em(root, 'base')

    # moldura: dois retângulos arredondados, o perfil de menor área é o anel
    fora_l, fora_a = LARGURA / 2 - RECUO, ALTURA / 2 - RECUO
    r_fora = max(RAIO_CANTO - RECUO, 0)
    sk2 = root.sketches.add(plano)
    retangulo_arredondado(sk2, fora_l, fora_a, r_fora)
    retangulo_arredondado(sk2, fora_l - MOLDURA, fora_a - MOLDURA, max(r_fora - MOLDURA, 0))
    anel = kit.perfil_por_area(sk2, maior=False)
    if kit.estilo_embutido(estilo):
        moldura = kit.embutir(placa, anel, EMBUTIDO_CAMADAS).bodies.item(0)
    else:
        moldura = ext.addSimple(anel, VI.createByString('relevo'), NB).bodies.item(0)
    moldura.name = 'slot2_moldura'
    kit.colorir(moldura, COR_MOLDURA)

    cores = [COR_BASE.lower(), COR_MOLDURA.lower()]   # slot = posição da cor: um slot por cor

    def slot_da(cor):
        if cor.lower() not in cores:
            cores.append(cor.lower())
        return cores.index(cor.lower()) + 1

    livre_l = fora_l - MOLDURA - MARGEM
    livre_a = fora_a - MOLDURA - MARGEM
    area = (-livre_l, -livre_a, livre_l, livre_a)
    if kit.estilo_embutido(estilo) and CONTORNO_MM:
        raise ValueError('CONTORNO_MM só com ESTILO_COR = relevo e FACE_NA_MESA = False: '
                         'no embutido o texto fica rente e o contorno por cima o cobriria')
    # contorno: base escura das letras deslocada para fora; o texto apoia em cima dele
    contorno = kit.contorno_texto(root, TEXTO, area, FONTE, 'base', 'contorno', CONTORNO_MM,
                                  TEXTO_PROP_MAX, espacamento=ESPACAMENTO)
    slot_contorno = slot_da(COR_CONTORNO) if contorno['corpos'] else None
    for i, b in enumerate(contorno['corpos']):
        b.name = f'slot{slot_contorno}_contorno_{i + 1}'
        kit.colorir(b, COR_CONTORNO)
    slot_texto = slot_da(COR_TEXTO)
    sk3 = root.sketches.add(kit.plano_em(root, 'base + contorno') if slot_contorno else plano)
    texto = kit.texto_que_cabe(sk3, TEXTO, area, FONTE, TEXTO_PROP_MAX, ESPACAMENTO)
    alt = texto['altura_mm']
    if alt < TEXTO_MIN_MM:
        raise RuntimeError(f'texto a {alt:.1f} mm fica abaixo de {TEXTO_MIN_MM} mm: '
                           'encurte o texto ou aumente LARGURA (ALTURA, se tiver mais linhas)')
    if kit.estilo_embutido(estilo):
        letras = kit.embutir(placa, texto['texto'], EMBUTIDO_CAMADAS)
    else:
        letras = ext.addSimple(texto['texto'], VI.createByString('relevo'), NB)
    for i in range(letras.bodies.count):
        b = letras.bodies.item(i)
        b.name = f'slot{slot_texto}_texto_{i + 1}'
        kit.colorir(b, COR_TEXTO)

    slots = {i + 1: cor for i, cor in enumerate(cores)}
    apoio = COR_CONTORNO if slot_contorno else COR_BASE
    if FACE_NA_MESA:
        kit.face_na_mesa(root)   # gira 180° em Y: a cor vai a z = 0
    app.activeViewport.fit()
    print(json.dumps(dict(peca='placa_texto', texto_mm=round(alt, 2),
                          bbox_texto_mm=texto['bbox_mm'], folga_texto_mm=texto['folga_mm'],
                          traco_texto_mm=texto['traco_mm'], aviso_texto=texto['aviso'],
                          contraste_texto=round(kit.contraste(COR_TEXTO, apoio), 1),
                          aviso_contraste=kit.aviso_contraste(COR_TEXTO, apoio),
                          contorno_mm=contorno['mm'], aviso_contorno=contorno['aviso'],
                          total_mm=[LARGURA, ALTURA,
                                    round((BASE_CAMADAS + (estilo == 'relevo') * (
                                        RELEVO_CAMADAS + (CONTORNO_CAMADAS if slot_contorno
                                                          else 0))) * CAMADA, 2)],
                          estilo_cor=estilo, face_na_mesa=FACE_NA_MESA,
                          aviso_face=kit.aviso_face_na_mesa(FACE_NA_MESA, FONTE, alt),
                          slots=slots), ensure_ascii=False))
