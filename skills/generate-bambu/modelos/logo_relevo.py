"""Logo em relevo: desenho do PRÓPRIO usuário (SVG ou DXF) sobre uma placa, uma cor por grupo.

slot1 = placa; slot2 em diante = cada cor de preenchimento do SVG (ou camada do Inkscape,
ou layer do DXF), na ordem do arquivo, até completar os slots da máquina. Só com arquivo
que o usuário entregou e cuja autoria passou pela triagem (logo dele ou licenciado, caso A
de referencias/limites.md): a skill importa o desenho, nunca gera o SVG.
Mude só o bloco de parâmetros e rode o arquivo inteiro com fusion_mcp_execute
(featureType "script"), com HELPERS apontando para a pasta helpers/ da skill e ARQUIVO
com o caminho do arquivo do usuário. O desenho é escalado para LARGURA_MM mantendo a
proporção; traço abaixo de 0,4 mm para com erro (com a largura que resolve), abaixo de
0,8 mm vai como aviso no JSON. Forma que o arquivo pinta por cima de outra corta a de baixo.
"""
import importlib
import json
import os
import sys

import adsk.core
import adsk.fusion

# --- parâmetros (mm) --------------------------------------------------------
ARQUIVO = r'<caminho do arquivo do usuário>'   # .svg ou .dxf, logo próprio ou licenciado
LARGURA_MM = 60.0      # largura do desenho; a altura segue a proporção do arquivo
MARGEM = 4.0           # placa livre em volta do desenho
RAIO_CANTO = 3.0       # canto da placa
BASE_CAMADAS = 25      # 25 x 0,12 = 3,00 mm
RELEVO_CAMADAS = 7     # 7 x 0,12 = 0,84 mm
COR_BASE = '#000000'   # PLA Black
COR_DESENHO = '#FFFFFF'  # PLA Jade White: grupo sem cor no arquivo (DXF, traço) e UMA_COR
CORES = {}             # cor do arquivo (ou camada) -> filamento: {'#0a2989': '#0A2989'}
UMA_COR = False        # True: o desenho inteiro num slot só, com COR_DESENHO
SLOTS = 4              # maquina.slots (AMS e AMS Lite: 4)
CHANFRO_BASE = 0.5     # aresta de baixo, contra o pé de elefante; 0 desliga
ACABAMENTO_TOPO = 'fillet'  # aresta de cima: 'fillet', 'chanfro' ou 'nenhum'
ACABAMENTO_MM = 0.8    # menor que MARGEM: o desenho não fica sobre a curva
ESTILO_COR = 'relevo'  # 'relevo' (por cima) ou 'embutido' (rente ao topo, liso)
EMBUTIDO_CAMADAS = 4   # 4 x 0,12 = 0,48 mm de cor embutida (3 a 5)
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
    if ARQUIVO.startswith('<'):
        raise RuntimeError('ARQUIVO ainda é o marcador: ponha o caminho do SVG ou DXF que o '
                           'usuário entregou (logo dele ou licenciado; a skill não gera o desenho)')
    if not os.path.isfile(ARQUIVO):
        raise RuntimeError(f'ARQUIVO {ARQUIVO!r} não existe: confira o caminho com o usuário')
    if os.path.splitext(ARQUIVO)[1].lower() not in ('.svg', '.dxf'):
        raise RuntimeError(f'ARQUIVO {os.path.basename(ARQUIVO)!r}: só .svg ou .dxf')
    kit.estilo_embutido(ESTILO_COR)
    app, des, root = kit.documento_novo()
    VI = adsk.core.ValueInput

    up = des.userParameters
    up.add('camada', VI.createByString(f'{CAMADA} mm'), 'mm', 'altura de camada')
    up.add('base', VI.createByString(f'{BASE_CAMADAS} * camada'), 'mm', 'placa')
    up.add('relevo', VI.createByString(f'{RELEVO_CAMADAS} * camada'), 'mm', 'desenho')

    # desenho do usuário no plano do topo da placa, escalado e centrado em (0, 0)
    desenho = kit.importar_desenho(root, ARQUIVO, kit.plano_em(root, 'base'), LARGURA_MM,
                                   UMA_COR)
    if desenho['nivel_traco'] == 'erro':
        raise RuntimeError(desenho['aviso_traco'])
    slots, aviso_cores = kit.slots_dos_grupos(desenho['grupos'], CORES, COR_DESENHO, COR_BASE,
                                              SLOTS, UMA_COR)

    # placa: retângulo arredondado em volta do desenho, com MARGEM
    meia_c = desenho['largura_mm'] / 2 + MARGEM
    meia_l = desenho['altura_mm'] / 2 + MARGEM
    sk = root.sketches.add(root.xYConstructionPlane)
    kit.retangulo_arredondado(sk, (0.0, 0.0), meia_c, meia_l, RAIO_CANTO)
    base = root.features.extrudeFeatures.addSimple(
        kit.perfil_por_area(sk), VI.createByString('base'), NB).bodies.item(0)
    base.name = 'slot1_base'
    kit.chanfro_base(base, CHANFRO_BASE, BASE_CAMADAS * CAMADA)
    kit.acabamento_topo(base, ACABAMENTO_TOPO, ACABAMENTO_MM, MARGEM, BASE_CAMADAS * CAMADA)
    kit.colorir(base, COR_BASE)

    # uma cor por grupo; o grupo de baixo é cortado pelos de cima (ordem do arquivo)
    perfis = [g['perfis'] for g in desenho['grupos']]
    if kit.estilo_embutido(ESTILO_COR):
        corpos = kit.embutir_grupos(base, perfis, EMBUTIDO_CAMADAS)
    else:
        corpos = kit.extrudar_grupos(root, perfis, 'relevo')
    contagem = {}
    for grupo, destino in zip(corpos, slots, strict=True):
        for b in grupo:
            n = contagem[destino['slot']] = contagem.get(destino['slot'], 0) + 1
            b.name = f'slot{destino["slot"]}_desenho_{n}'
            kit.colorir(b, destino['cor'])

    app.activeViewport.fit()
    print(json.dumps(dict(
        peca='logo_relevo', arquivo=os.path.basename(ARQUIVO), separado_por=desenho['por'],
        grupos=[dict(chave=g['chave'], slot=d['slot'], cor=d['cor'], perfis=g['n_perfis'],
                     corpos=len(c), traco_mm=g['traco_mm'])
                for g, d, c in zip(desenho['grupos'], slots, corpos, strict=True)],
        desenho_mm=[desenho['largura_mm'], desenho['altura_mm']],
        total_mm=[round(2 * meia_c, 2), round(2 * meia_l, 2),
                  round((BASE_CAMADAS + (ESTILO_COR == 'relevo') * RELEVO_CAMADAS) * CAMADA, 2)],
        traco_mm=desenho['traco_mm'], aviso_traco=desenho['aviso_traco'],
        avisos=desenho['avisos'], aviso_cores=aviso_cores, estilo_cor=ESTILO_COR,
        slots={1: COR_BASE.lower(), **{d['slot']: d['cor'] for d in slots}}), ensure_ascii=False))
