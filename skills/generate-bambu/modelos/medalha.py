"""Medalha ou ímã de geladeira: disco com borda, texto em arco e nome, ímã embutido.

slot1 = disco (e argola, se ARGOLA), slot2 = borda + texto em arco + nome (mesma cor,
mesmo slot; uma letra por corpo). Mude só o bloco de parâmetros e rode o arquivo
inteiro com fusion_mcp_execute (featureType "script"), com HELPERS apontando para a
pasta helpers/ da skill.

O ímã entra num bolsão fechado dentro do disco (IMA_MODO = 'embutido', kit.bolsao_ima):
a impressão PAUSA na camada que o JSON traz (`pausa_camada` e `mensagem_ima`), você põe
o ímã e continua; o disco fecha por cima e o ímã some. Fica a IMA_PISO_CAMADAS da face
de trás (a da mesa, que encosta na geladeira): quanto mais fino o piso, mais o ímã
segura. IMA_MODO = 'fundo' abre o bolsão por trás (ímã colado depois, sem pausa) e
IMA = '' tira o ímã. ARGOLA = True põe a argola no alto para fita (medalha).
O texto em arco (TEXTO_ARCO) corre junto da borda, em cima ou embaixo (ARCO_LADO), e
o nome do meio encolhe para dentro dele. Abaixo de TEXTO_MIN_MM o script para com erro.
"""
import importlib
import json
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
DIAMETRO = 70.0
TEXTO = 'Ana'          # nome no meio; '' deixa só o arco
TEXTO_ARCO = 'Com amor'  # texto em arco junto da borda; '' desliga
ARCO_LADO = 'cima'     # 'cima' ou 'baixo'
ARCO_FAIXA = 11.0      # largura da faixa do texto em arco
BORDA = 2.5            # largura do anel em relevo
RECUO = 1.5            # distância do anel até a beira do disco
MARGEM = 1.5           # folga entre anel e texto em arco
BASE_CAMADAS = 30      # 30 x 0,12 = 3,60 mm
RELEVO_CAMADAS = 7     # 7 x 0,12 = 0,84 mm (borda e textos)
IMA = '8x2'            # ímã de neodímio Ø x altura: '6x3', '8x2' ou '10x3'; '' sem ímã
IMA_MODO = 'embutido'  # 'embutido' (pausa na impressão) ou 'fundo' (colado por trás)
IMA_PISO_CAMADAS = 5   # 5 x 0,12 = 0,60 mm entre o ímã e a geladeira
ARGOLA = False         # True: argola no alto para fita ou corrente
ARGOLA_RAIO = 5.0      # raio de fora da argola
ARGOLA_FURO = 4.0      # diâmetro do furo da fita
FONTE = 'Arial Black'
TEXTO_MIN_MM = 6.0
TEXTO_PROP_MAX = 0.6     # letra <= 60% da altura livre
COR_BASE = '#1f3a93'
COR_RELEVO = '#f1c40f'
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'fillet'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.8    # menor que RECUO: a borda não fica sobre a curva
ESTILO_COR = 'relevo'  # textos 'relevo' (por cima) ou 'embutido' (rente ao disco, liso)
EMBUTIDO_CAMADAS = 4   # 4 x 0,12 = 0,48 mm de cor embutida (3 a 5)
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
    raio = DIAMETRO / 2
    espessura = BASE_CAMADAS * CAMADA
    if not (TEXTO or TEXTO_ARCO):
        raise RuntimeError('medalha sem texto: preencha TEXTO ou TEXTO_ARCO')

    kit = carregar_kit()
    embutido = kit.estilo_embutido(ESTILO_COR)
    if IMA:
        m = kit.medidas_ima(IMA, espessura, IMA_MODO, IMA_PISO_CAMADAS)
        teto = BASE_CAMADAS - IMA_PISO_CAMADAS - m['profundidade_camadas']
        # a cor embutida desce do topo: sobre o ímã ainda tem de sobrar a pele mínima
        if embutido and IMA_MODO == 'embutido' and teto < kit.PELE_MIN_CAMADAS + EMBUTIDO_CAMADAS:
            precisa = IMA_PISO_CAMADAS + m['profundidade_camadas'] + kit.PELE_MIN_CAMADAS \
                + EMBUTIDO_CAMADAS
            raise RuntimeError(f'texto embutido come o teto do ímã: use BASE_CAMADAS >= {precisa} '
                               "ou ESTILO_COR = 'relevo'")
    cm = kit.cm
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ext = root.features.extrudeFeatures
    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('base', VI.createByString(f'{BASE_CAMADAS} * camada'), 'mm', 'disco')
    up.add('relevo', VI.createByString(f'{RELEVO_CAMADAS} * camada'), 'mm', 'borda e textos')

    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(raio))
    disco = ext.addSimple(sk.profiles.item(0), VI.createByString('base'), NB).bodies.item(0)
    disco.name = 'slot1_disco'
    if ARGOLA:
        if ARGOLA_RAIO - ARGOLA_FURO / 2 < 2.0:
            raise RuntimeError('argola com menos de 2 mm de plástico em volta do furo')
        # argola entra no disco (junta firme) e o furo fica todo fora dele
        ya = raio + ARGOLA_RAIO / 3 + ARGOLA_FURO / 2
        ska = root.sketches.add(root.xYConstructionPlane)
        ska.sketchCurves.sketchCircles.addByCenterRadius(P(0, cm(ya), 0), cm(ARGOLA_RAIO))
        ska.sketchCurves.sketchCircles.addByCenterRadius(P(0, cm(ya), 0), cm(ARGOLA_FURO / 2))
        ai = ext.createInput(kit.perfil_por_area(ska), JOIN)
        ai.setDistanceExtent(False, VI.createByString('base'))
        ai.participantBodies = [disco]
        ext.add(ai)

    # encaixe antes do chanfro: ímã no centro, a face de trás encosta na geladeira
    ima = kit.bolsao_ima(disco, 0.0, 0.0, IMA, IMA_MODO, IMA_PISO_CAMADAS) if IMA else None
    kit.chanfro_base(disco, CHANFRO_BASE, espessura)
    kit.acabamento_topo(disco, ACABAMENTO_TOPO, ACABAMENTO_MM, RECUO, espessura)
    kit.colorir(disco, COR_BASE)

    plano = kit.plano_em(root, 'base')
    r_fora = raio - RECUO
    r_dentro = r_fora - BORDA
    sk2 = root.sketches.add(plano)
    sk2.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(r_fora))
    sk2.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(r_dentro))
    anel = ext.addSimple(kit.perfil_por_area(sk2, maior=False), VI.createByString('relevo'),
                         NB).bodies.item(0)
    anel.name = 'slot2_borda'
    kit.colorir(anel, COR_RELEVO)

    def cor_por_cima(perfil, prefixo):
        if embutido:
            letras = kit.embutir(disco, perfil, EMBUTIDO_CAMADAS)
        else:
            letras = ext.addSimple(perfil, VI.createByString('relevo'), NB)
        for i in range(letras.bodies.count):
            b = letras.bodies.item(i)
            b.name = f'slot2_{prefixo}_{i + 1}'
            kit.colorir(b, COR_RELEVO)

    r_livre = r_dentro - MARGEM
    arco = {}
    if TEXTO_ARCO:
        sk3 = root.sketches.add(plano)
        arco = kit.texto_em_arco(sk3, TEXTO_ARCO, r_livre - ARCO_FAIXA, r_livre, FONTE,
                                 ARCO_LADO, TEXTO_PROP_MAX)
        if arco['altura_mm'] < TEXTO_MIN_MM:
            raise RuntimeError(f"texto em arco a {arco['altura_mm']:.1f} mm fica abaixo de "
                               f'{TEXTO_MIN_MM} mm: encurte TEXTO_ARCO ou aumente DIAMETRO')
        cor_por_cima(arco['texto'], 'arco')
        r_livre -= ARCO_FAIXA

    texto = {}
    if TEXTO:
        # retângulo inscrito no miolo: largura 2·r·cos30, altura r (folgado)
        meia = r_livre * 0.866
        sk4 = root.sketches.add(plano)
        texto = kit.texto_que_cabe(sk4, TEXTO, (-meia, -r_livre / 2, meia, r_livre / 2), FONTE,
                                   TEXTO_PROP_MAX)
        if texto['altura_mm'] < TEXTO_MIN_MM:
            raise RuntimeError(f"nome a {texto['altura_mm']:.1f} mm fica abaixo de "
                               f'{TEXTO_MIN_MM} mm: encurte TEXTO ou aumente DIAMETRO')
        cor_por_cima(texto['texto'], 'texto')

    app.activeViewport.fit()
    alto = DIAMETRO + (ARGOLA_RAIO / 3 + ARGOLA_FURO / 2 + ARGOLA_RAIO if ARGOLA else 0)
    print(json.dumps(dict(peca='medalha',
                          texto_mm=texto.get('altura_mm') and round(texto['altura_mm'], 2),
                          bbox_texto_mm=texto.get('bbox_mm'), folga_texto_mm=texto.get('folga_mm'),
                          traco_texto_mm=texto.get('traco_mm'), aviso_texto=texto.get('aviso'),
                          texto_arco_mm=arco.get('altura_mm') and round(arco['altura_mm'], 2),
                          angulo_arco_graus=arco.get('angulo_graus'),
                          folga_arco_mm=arco.get('folga_mm'), aviso_arco=arco.get('aviso'),
                          contraste_texto=round(kit.contraste(COR_RELEVO, COR_BASE), 1),
                          aviso_contraste=kit.aviso_contraste(COR_RELEVO, COR_BASE),
                          ima=ima and {k: ima[k] for k in ('ima', 'modo', 'diametro_mm',
                                                           'profundidade_mm', 'z_mm')},
                          pausa_camada=ima and ima['pausa_camada'],
                          mensagem_ima=ima and ima['mensagem'],
                          total_mm=[DIAMETRO, round(alto, 2),
                                    round((BASE_CAMADAS + RELEVO_CAMADAS) * CAMADA, 2)],
                          estilo_cor=ESTILO_COR,
                          slots={1: COR_BASE, 2: COR_RELEVO}), ensure_ascii=False))
