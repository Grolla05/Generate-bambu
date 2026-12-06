"""Porta-copo redondo: disco com borda em relevo e texto embutido, duas cores.

slot1 = disco, slot2 = borda + texto (mesma cor, mesmo slot).
O copo apoia só no anel. Por padrão (ESTILO_COR = 'embutido') o texto entra rente
ao disco, EMBUTIDO_CAMADAS de fundo: superfície lisa, a condensação não fica presa
entre as letras e o texto não gasta. Com 'relevo', o texto fica por cima, mas abaixo
da borda: a borda tem BORDA_CAMADAS e o texto, menos (TEXTO_CAMADAS), com pelo
menos FOLGA_COPO_CAMADAS de diferença.
Mude só o bloco de parâmetros e rode o arquivo inteiro com fusion_mcp_execute
(featureType "script"), com HELPERS apontando para a pasta helpers/ da skill.
Chanfro na aresta de baixo contra empenamento. O texto encolhe até caber no
miolo; TEXTO = '' deixa só a borda. TEXTO_ARCO põe um texto em arco junto da
borda (em cima ou embaixo, ARCO_LADO), na mesma cor e altura do texto do meio,
que encolhe para dentro do arco; '' (padrão) desliga. FACE_NA_MESA = True
imprime a face decorada na placa texturizada: borda e texto entram embutidos,
rentes ao disco, e o copo apoia na face lisa inteira.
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
TEXTO_ARCO = ''        # texto em arco junto da borda; '' desliga
ARCO_LADO = 'cima'     # 'cima' ou 'baixo'
ARCO_FAIXA = 12.0      # largura da faixa do texto em arco, da folga da borda para dentro
BORDA = 3.0            # largura do anel em relevo
RECUO = 1.0            # distância do anel até a beira do disco
MARGEM = 4.0           # folga entre anel e texto
BASE_CAMADAS = 30      # 30 x 0,12 = 3,60 mm
BORDA_CAMADAS = 12     # 12 x 0,12 = 1,44 mm: o copo apoia aqui
TEXTO_CAMADAS = 7      # 7 x 0,12 = 0,84 mm, abaixo da borda
CHANFRO_BASE = 0.6     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'fillet'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.6    # menor que RECUO: a borda não fica sobre a curva
ESTILO_COR = 'embutido'  # texto 'embutido' (rente ao disco, liso) ou 'relevo' (por cima)
EMBUTIDO_CAMADAS = 4   # 4 x 0,12 = 0,48 mm de texto embutido (3 a 5)
FACE_NA_MESA = False   # True: face decorada na mesa (placa texturizada), cor embutida
FONTE = 'Arial Black'
TEXTO_MIN_MM = 6.0
TEXTO_PROP_MAX = 0.6     # letra <= 60% da altura livre
COR_BASE = '#2d6a4f'
COR_RELEVO = '#f1c40f'
# ----------------------------------------------------------------------------

HELPERS = r'<pasta da skill>/helpers'   # o agente troca pela pasta real da skill
CAMADA = 0.12
FOLGA_COPO_CAMADAS = 3  # 0,36 mm: o fundo do copo não encosta nas letras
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
    if (ESTILO_COR == 'relevo' and not FACE_NA_MESA and (TEXTO or TEXTO_ARCO)
            and BORDA_CAMADAS - TEXTO_CAMADAS < FOLGA_COPO_CAMADAS):
        raise RuntimeError(f'borda com {BORDA_CAMADAS} camadas e texto com {TEXTO_CAMADAS}: o copo '
                           f'encosta nas letras; deixe a borda {FOLGA_COPO_CAMADAS} camadas acima')
    kit = carregar_kit()
    estilo = kit.estilo_da_face(ESTILO_COR, FACE_NA_MESA)   # na mesa, sempre embutido
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures

    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('base', VI.createByString(f'{BASE_CAMADAS} * camada'), 'mm', 'disco')
    up.add('borda', VI.createByString(f'{BORDA_CAMADAS} * camada'), 'mm', 'anel, onde o copo apoia')
    up.add('texto', VI.createByString(f'{TEXTO_CAMADAS} * camada'), 'mm', 'texto, abaixo da borda')

    raio = DIAMETRO / 2
    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(raio))
    disco = ext.addSimple(sk.profiles.item(0), VI.createByString('base'), NB).bodies.item(0)
    disco.name = 'slot1_base'

    # chanfro só na aresta de baixo (z = 0), antes do relevo
    kit.chanfro_base(disco, CHANFRO_BASE, BASE_CAMADAS * CAMADA, FACE_NA_MESA, RECUO)
    kit.acabamento_topo(disco, ACABAMENTO_TOPO, ACABAMENTO_MM, RECUO, BASE_CAMADAS * CAMADA,
                        FACE_NA_MESA)
    kit.colorir(disco, COR_BASE)

    plano = kit.plano_em(root, 'base')

    # anel: dois círculos, o perfil de menor área é o anel
    r_fora = raio - RECUO
    r_dentro = r_fora - BORDA
    sk2 = root.sketches.add(plano)
    sk2.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(r_fora))
    sk2.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(r_dentro))
    anel_prof = kit.perfil_por_area(sk2, maior=False)
    if FACE_NA_MESA:   # borda em relevo ficaria na mesa com o disco no ar: entra embutida
        anel = kit.embutir(disco, anel_prof, EMBUTIDO_CAMADAS).bodies.item(0)
    else:
        anel = ext.addSimple(anel_prof, VI.createByString('borda'), NB).bodies.item(0)
    anel.name = 'slot2_borda'
    kit.colorir(anel, COR_RELEVO)

    r_livre = r_dentro - MARGEM
    arco = {}
    if TEXTO_ARCO:
        sk4 = root.sketches.add(plano)
        arco = kit.texto_em_arco(sk4, TEXTO_ARCO, r_livre - ARCO_FAIXA, r_livre, FONTE,
                                 ARCO_LADO, TEXTO_PROP_MAX)
        if arco['altura_mm'] < TEXTO_MIN_MM:
            raise RuntimeError(f"texto em arco a {arco['altura_mm']:.1f} mm fica abaixo de "
                               f'{TEXTO_MIN_MM} mm: encurte TEXTO_ARCO ou aumente ARCO_FAIXA')
        if kit.estilo_embutido(estilo):
            letras = kit.embutir(disco, arco['texto'], EMBUTIDO_CAMADAS)
        else:
            letras = ext.addSimple(arco['texto'], VI.createByString('texto'), NB)
        for i in range(letras.bodies.count):
            b = letras.bodies.item(i)
            b.name = f'slot2_arco_{i + 1}'
            kit.colorir(b, COR_RELEVO)
        r_livre -= ARCO_FAIXA   # o texto do meio fica dentro do arco

    alt, texto = None, {}
    if TEXTO:
        # retângulo inscrito no miolo: largura 2·r·cos30, altura r (folgado)
        meia = r_livre * 0.866
        sk3 = root.sketches.add(plano)
        area = (-meia, -r_livre / 2, meia, r_livre / 2)
        texto = kit.texto_que_cabe(sk3, TEXTO, area, FONTE, TEXTO_PROP_MAX)
        alt = texto['altura_mm']
        if alt < TEXTO_MIN_MM:
            raise RuntimeError(f'texto a {alt:.1f} mm fica abaixo de {TEXTO_MIN_MM} mm: '
                               'encurte o texto ou aumente DIAMETRO')
        if kit.estilo_embutido(estilo):
            letras = kit.embutir(disco, texto['texto'], EMBUTIDO_CAMADAS)
        else:
            letras = ext.addSimple(texto['texto'], VI.createByString('texto'), NB)
        for i in range(letras.bodies.count):
            b = letras.bodies.item(i)
            b.name = f'slot2_texto_{i + 1}'
            kit.colorir(b, COR_RELEVO)

    if FACE_NA_MESA:
        kit.face_na_mesa(root)   # gira 180° em Y: a cor vai a z = 0
    app.activeViewport.fit()
    print(json.dumps(dict(peca='porta_copo', texto_mm=alt and round(alt, 2),
                          bbox_texto_mm=texto.get('bbox_mm'),
                          folga_texto_mm=texto.get('folga_mm'),
                          traco_texto_mm=texto.get('traco_mm'),
                          aviso_texto=texto.get('aviso'),
                          texto_arco_mm=arco.get('altura_mm') and round(arco['altura_mm'], 2),
                          angulo_arco_graus=arco.get('angulo_graus'),
                          folga_arco_mm=arco.get('folga_mm'),
                          aviso_arco=arco.get('aviso'),
                          contraste_texto=round(kit.contraste(COR_RELEVO, COR_BASE), 1),
                          aviso_contraste=kit.aviso_contraste(COR_RELEVO, COR_BASE),
                          total_mm=[DIAMETRO, DIAMETRO,
                                    round((BASE_CAMADAS + (not FACE_NA_MESA) * BORDA_CAMADAS)
                                          * CAMADA, 2)],
                          apoio_copo='anel' if not FACE_NA_MESA else 'face',
                          borda_acima_do_texto_mm=round(
                              (not FACE_NA_MESA) * (BORDA_CAMADAS - (estilo == 'relevo')
                                                    * TEXTO_CAMADAS) * CAMADA, 2),
                          estilo_cor=estilo, face_na_mesa=FACE_NA_MESA,
                          aviso_face=kit.aviso_face_na_mesa(FACE_NA_MESA, FONTE, alt,
                                                            arco.get('altura_mm')),
                          slots={1: COR_BASE, 2: COR_RELEVO}), ensure_ascii=False))
