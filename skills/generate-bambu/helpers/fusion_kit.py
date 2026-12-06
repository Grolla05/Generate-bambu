"""Peças comuns aos modelos de `modelos/`: um conserto aqui vale para todos.

Por que existe: `colorir()` estava copiado nos 5 modelos e `texto_que_cabe()` em 3.
Toda melhoria de acabamento (texto, chanfro, borda) teria de ser feita cinco vezes
e podia divergir. Os modelos ficam só com parâmetros e composição.

Roda DENTRO do Fusion. O modelo importa este arquivo pela pasta da skill, como o
passo 3 importa `agrupar_3mf.py`, com `importlib.reload` (o Python do Fusion
continua vivo depois que o plugin atualiza). Último recurso: colar o arquivo
inteiro no começo do script.

As funções puras (sem `adsk`) também rodam fora do Fusion, para os testes.
"""

import math
import os
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET

try:
    import adsk.core
    import adsk.fusion
except ImportError:          # fora do Fusion: só as funções puras servem
    adsk = None

CAMADA = 0.12
CHANFRO_BASE = 0.5   # aresta de baixo: tira o pé de elefante (fdm-a1.md: 0,5 a 1 mm)
CHANFRO_MAX = 1.0
# traço fino some no slicer; mesmos limites de agrupar_3mf (o teste cobra)
PAREDE_AVISO_MM = 0.8
PAREDE_ERRO_MM = 0.4
# traço (perna da letra) / altura nominal da fonte, aproximado (Arial Black 12-18%,
# Arial 8-10%); fonte fora da tabela usa o menor valor, para errar do lado do aviso
TRACO_FONTE = {
    'Arial Black': 0.15,
    'Impact': 0.13,
    'Verdana': 0.10,
    'Tahoma': 0.10,
    'Arial': 0.09,
    'Calibri': 0.08,
    # medidas no Fusion 2707 (Windows 11), 06/12/2026: 60% do traço médio
    # (2 × área / perímetro de 'HAMBURGEFONTS'), a mesma escala por baixo de Arial
    # Black e Impact. A altura do Fusion é a da maiúscula: o traço real é maior.
    'Segoe UI Black': 0.15,
    'Comic Sans MS Bold': 0.12,   # ' Bold' no fim liga o negrito (textStyle)
    'Comic Sans MS': 0.08,
    'Franklin Gothic Medium': 0.09,
    'Segoe Print': 0.07,
    'Stencil': 0.11,                         # vem com o Office, não com o Windows
    'Gill Sans Ultra Bold Condensed': 0.16,  # idem
}
# fonte por uso: todas testadas no Fusion, traço >= 0,8 mm a partir de 8 mm de letra
FONTES_ESTILO = {
    'padrao': 'Arial Black',
    'pesada': 'Segoe UI Black',
    'arredondada': 'Comic Sans MS Bold',   # lembrancinha, convite, criança
    'condensada': 'Impact',                # nome longo: ~60% da largura da Arial Black
    'stencil': 'Stencil',                  # do Office; sem ele, o Fusion recusa o nome
}
# o contorno da letra se sobrepõe a si mesmo e a extrusão falha (ASM_INCONS_REL)
FONTES_RECUSADAS = ('Bahnschrift',)
ESPACAMENTO_MIN = -10.0   # characterSpacing do Fusion, em %: 10 abre ~0,08 × altura por vão
ESPACAMENTO_MAX = 50.0    # mais que isso solta as letras e o nome deixa de ser palavra
CONTRASTE_MIN = 3.0  # razão de contraste WCAG (texto grande, 1.4.3/1.4.11): abaixo, some
# Bambu PLA Basic, cópia de `CATALOGO_PADRAO` de scripts/cores.py (o kit roda no
# Fusion e não importa scripts/); o teste cobra que as duas listas são iguais
CORES_CATALOGO = (
    ('Jade White', '#FFFFFF'), ('Black', '#000000'), ('Light Gray', '#D1D3D5'),
    ('Gray', '#8E9089'), ('Silver', '#A6A9AA'), ('Red', '#C12E1F'), ('Orange', '#FF6A13'),
    ('Yellow', '#F4EE2A'), ('Sunflower Yellow', '#FEC600'), ('Bambu Green', '#00AE42'),
    ('Mistletoe Green', '#3F8E43'), ('Cyan', '#0086D6'), ('Blue', '#0A2989'),
    ('Purple', '#5E43B7'), ('Magenta', '#EC008C'), ('Pink', '#F55A74'), ('Brown', '#9D432C'),
    ('Beige', '#F7E6DE'), ('Gold', '#E4BD68'),
)
# contorno (outline) do texto: base escura deslocada para fora do perfil das letras,
# por baixo delas; 0 desliga
CONTORNO_MM = 1.0
CONTORNO_MIN = 0.8   # abaixo de 0,8 mm o slicer some com a linha (PAREDE_AVISO_MM)
CONTORNO_MAX = 1.2   # acima disso vira borda grossa e engole a letra pequena
PROP_TEXTO = 0.6     # altura nominal da letra <= 60% da altura livre: sempre sobra respiro
ARCO_MAX = 140.0     # texto em arco ocupa no máximo 140° do círculo: mais que isso deita a letra
APARENCIA_BASE = ('Fusion Appearance Library', 'Paint - Enamel Glossy (Yellow)')
_RE_HEX = re.compile(r'^#[0-9a-fA-F]{6}$')


# --- funções puras ----------------------------------------------------------

def cm(mm):
    """A API do Fusion mede em centímetro; os modelos, em milímetro."""
    return mm / 10.0


def hex_para_rgb(hexcor):
    """'#1f4e9c' -> (31, 78, 156). Recusa o que não for #rrggbb."""
    if not isinstance(hexcor, str) or not _RE_HEX.match(hexcor):
        raise ValueError(f'cor {hexcor!r} fora do padrão #rrggbb')
    return tuple(int(hexcor[i:i + 2], 16) for i in (1, 3, 5))


def fator_texto(larg, alt, livre_l, livre_a):
    """Escala que faz o texto caber nos dois eixos: < 1 encolhe, >= 1 já cabe.

    Mede a altura REAL (acento e descendente passam da altura nominal da fonte),
    não só a largura.
    """
    if larg <= 0 or alt <= 0:
        raise ValueError(f'texto sem tamanho: {larg} x {alt} mm')
    return min(livre_l / larg, livre_a / alt)


def linhas_texto(texto):
    """Linhas do texto: quebra só no `\\n` explícito, sem espaço nas pontas.

    Recusa texto vazio e linha em branco (dois `\\n` seguidos ou nas pontas): a
    linha vazia ocupa altura e descentra o conjunto sem aparecer.
    """
    linhas = [linha.strip() for linha in texto.split('\n')]
    if not all(linhas):
        raise ValueError(f'texto {texto!r} vazio ou com linha em branco')
    return linhas


def altura_inicial(livre_a, prop_max, n_linhas=1):
    """Altura nominal de partida da letra: `prop_max` da altura livre, dividida pelas linhas.

    Com uma linha é a regra de sempre (60% da altura livre); com várias, o
    conjunto parte do mesmo respiro e a medida da bounding box encolhe o resto
    (a entrelinha da fonte conta).
    """
    if n_linhas < 1:
        raise ValueError(f'{n_linhas} linhas')
    return prop_max * livre_a / n_linhas


def arco_que_cabe(larg, alto, alt, r_dentro, r_fora, lado='cima', prop_max=PROP_TEXTO,
                  angulo_max=ARCO_MAX):
    """Altura nominal e ângulo do texto em arco na faixa entre `r_dentro` e `r_fora` (mm).

    `larg` x `alto` é a bounding box do texto reto medido com a letra a `alt` mm.
    A letra parte de `prop_max` da largura da faixa e encolhe até a altura real
    caber na faixa e o comprimento ocupar até `angulo_max` graus. O ângulo é
    medido na linha de base, com a letra no meio da faixa: em cima o pé fica
    para dentro (raio menor, o texto abre mais), embaixo para fora. Devolve
    (altura_mm, angulo_graus).
    """
    faixa = r_fora - r_dentro
    if faixa <= 0 or r_dentro <= 0:
        raise ValueError(f'faixa do arco de {r_dentro} a {r_fora} mm')
    if lado not in ('cima', 'baixo'):
        raise ValueError(f"lado {lado!r}: use 'cima' ou 'baixo'")
    if larg <= 0 or alto <= 0 or alt <= 0:
        raise ValueError(f'texto sem tamanho: {larg} x {alto} mm a {alt} mm')
    k = min(prop_max * faixa / alt,    # respiro, como no texto reto
            faixa / alto)              # altura real (acento) cabe na faixa
    # linha de base com a letra deste tamanho no meio da faixa; letra menor só
    # afasta a base do centro em cima, então o limite continua valendo
    sobra = (faixa - alto * k) / 2
    raio = r_dentro + sobra if lado == 'cima' else r_fora - sobra
    k = min(k, math.radians(angulo_max) * raio / larg)
    return alt * k, math.degrees(larg * k / raio)


def folgas_texto(bbox, area):
    """Sobra do texto até cada lado da área livre, em mm: (esquerda, baixo, direita, cima).

    `bbox` e `area` são (x0, y0, x1, y1). Valor negativo = texto passou da área.
    """
    return (bbox[0] - area[0], bbox[1] - area[1], area[2] - bbox[2], area[3] - bbox[3])


def checar_chanfro(mm, espessura_mm=None):
    """Chanfro da aresta de baixo em mm: 0 desliga; até CHANFRO_MAX e abaixo da espessura."""
    if mm < 0 or mm > CHANFRO_MAX:
        raise ValueError(f'chanfro de base {mm} mm fora de 0 a {CHANFRO_MAX} mm')
    if espessura_mm is not None and mm and mm >= espessura_mm / 2:
        raise ValueError(f'chanfro de {mm} mm come metade da espessura de {espessura_mm} mm')
    return mm


def traco_estimado(fonte, altura_mm):
    """Espessura aproximada da perna da letra em mm: altura × proporção da fonte."""
    return altura_mm * TRACO_FONTE.get(fonte, min(TRACO_FONTE.values()))


def aviso_traco(fonte, altura_mm):
    """Texto do aviso quando o traço estimado fica abaixo de PAREDE_AVISO_MM, ou None."""
    traco = traco_estimado(fonte, altura_mm)
    if traco >= PAREDE_AVISO_MM:
        return None
    fora = '' if fonte in TRACO_FONTE else ' (fonte fora da tabela, estimativa por baixo)'
    efeito = 'não sai' if traco < PAREDE_ERRO_MM else 'pode sumir no slicer'
    return (f'{fonte} a {altura_mm:.1f} mm tem traço de ~{traco:.2f} mm{fora}: {efeito}; '
            'aumente o texto ou use fonte mais grossa (Arial Black)')


def fonte_e_estilo(fonte):
    """('Comic Sans MS', True) para 'Comic Sans MS Bold': nome que o Fusion aceita e negrito.

    Recusa as fontes de FONTES_RECUSADAS, que o Fusion desenha mas não extruda.
    """
    if fonte.startswith(FONTES_RECUSADAS):
        raise ValueError(f'fonte {fonte!r}: o contorno das letras se sobrepõe e a extrusão '
                         f'falha no Fusion; use uma de FONTES_ESTILO ({FONTES_ESTILO["padrao"]})')
    if fonte.endswith(' Bold'):
        return fonte[:-len(' Bold')], True
    return fonte, False


def checar_espacamento(pct):
    """Espaçamento entre letras em % (characterSpacing): de ESPACAMENTO_MIN a ESPACAMENTO_MAX."""
    if not ESPACAMENTO_MIN <= pct <= ESPACAMENTO_MAX:
        raise ValueError(f'espaçamento de {pct}% fora de {ESPACAMENTO_MIN:g} a '
                         f'{ESPACAMENTO_MAX:g}%')
    return pct


def luminancia(hexcor):
    """Luminância relativa do WCAG 2.x (0 = preto, 1 = branco) de '#rrggbb'."""
    def linear(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (linear(c) for c in hex_para_rgb(hexcor))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(cor1, cor2):
    """Razão de contraste do WCAG entre duas cores: 1 (iguais) a 21 (preto e branco)."""
    clara, escura = sorted((luminancia(cor1), luminancia(cor2)), reverse=True)
    return (clara + 0.05) / (escura + 0.05)


def _pares_de_cor(catalogo):
    """(nome, hex) de cada filamento: aceita pares ou os dicts de cores.json."""
    for item in catalogo:
        yield (item['nome'], item['cor']) if isinstance(item, dict) else tuple(item)


def cor_de_mais_contraste(cor_apoio, catalogo=CORES_CATALOGO):
    """(nome, hex, razão) do filamento do catálogo que mais contrasta com `cor_apoio`."""
    pares = list(_pares_de_cor(catalogo))
    if not pares:
        raise ValueError('catálogo de cores vazio')
    nome, cor = max(pares, key=lambda p: contraste(p[1], cor_apoio))
    return nome, cor, contraste(cor, cor_apoio)


def aviso_contraste(cor_texto, cor_apoio, catalogo=CORES_CATALOGO, minimo=CONTRASTE_MIN):
    """Texto do aviso quando o texto quase não se lê sobre a cor onde apoia, ou None.

    Abaixo de `minimo` (3:1, o do WCAG para texto grande) sugere o filamento do
    catálogo de maior contraste com o apoio, ou o contorno escuro (CONTORNO_MM),
    que resolve sem trocar a paleta. Amarelo sobre branco dá ~1,2:1.
    """
    razao = contraste(cor_texto, cor_apoio)
    if razao >= minimo:
        return None
    nome, cor, melhor = cor_de_mais_contraste(cor_apoio, catalogo)
    return (f'texto {cor_texto.lower()} sobre {cor_apoio.lower()}: contraste {razao:.1f}:1, '
            f'abaixo de {minimo:g}:1, quase não se lê; use {nome} {cor} no texto '
            f'({melhor:.1f}:1) ou ligue o contorno (CONTORNO_MM) em cor escura')


def checar_contorno(mm):
    """Contorno do texto em mm: 0 desliga; senão de CONTORNO_MIN a CONTORNO_MAX."""
    if mm and not CONTORNO_MIN <= mm <= CONTORNO_MAX:
        raise ValueError(f'contorno de {mm} mm fora de {CONTORNO_MIN} a {CONTORNO_MAX} mm '
                         '(0 desliga)')
    return mm


def nome_da_cor(hexcor):
    """Nome da appearance no contrato `cor_#rrggbb` (minúsculo)."""
    hex_para_rgb(hexcor)
    return 'cor_' + hexcor.lower()


# acabamento das arestas de cima (A1): aresta viva corta a mão, lasca e marca as camadas
ACABAMENTOS = ('fillet', 'chanfro', 'nenhum')
ACABAMENTO_TOPO = 'fillet'
ACABAMENTO_MM = 0.8   # fillet 0,5 a 1 mm; chanfro 0,4 a 0,6 mm
ACABAMENTO_MAX = 1.5


def checar_acabamento(modo, mm, margem_mm=None, espessura_mm=None):
    """Tamanho efetivo do acabamento de topo em mm (0 = nada a fazer).

    `modo` é 'fillet', 'chanfro' ou 'nenhum'; 'nenhum' ou `mm = 0` desligam.
    `margem_mm` é a distância da beira do topo até o relevo mais próximo (RECUO,
    MARGEM): o acabamento ocupa `mm` dessa faixa, então precisa ser MENOR que ela,
    senão o relevo fica pendurado sobre a curva. `espessura_mm` é a medida mais fina
    que o acabamento come (altura da placa, parede da caixa): como `checar_chanfro`,
    recusa comer metade dela.
    """
    if modo not in ACABAMENTOS:
        raise ValueError(f'ACABAMENTO_TOPO {modo!r}: use um de {", ".join(ACABAMENTOS)}')
    if modo == 'nenhum' or mm == 0:
        return 0
    if mm < 0 or mm > ACABAMENTO_MAX:
        raise ValueError(f'{modo} de topo {mm} mm fora de 0 a {ACABAMENTO_MAX} mm')
    if margem_mm is not None and mm >= margem_mm:
        raise ValueError(f'{modo} de topo de {mm} mm não cabe na margem de {margem_mm} mm até '
                         'o relevo: o relevo ficaria pendurado sobre a curva; diminua '
                         'ACABAMENTO_MM ou aumente a margem (RECUO/MARGEM)')
    if espessura_mm is not None and mm >= espessura_mm / 2:
        raise ValueError(f'{modo} de topo de {mm} mm come metade da espessura de '
                         f'{espessura_mm} mm')
    return mm


# cantos internos (A2): canto vivo de dentro acumula sujeira, concentra tensão e racha
RAIO_FUNDO_MAX = 3.0


def checar_raio_canto(raio_mm, parede_mm, menor_lado_mm=None):
    """Raio do canto de DENTRO, em mm, para um fillet vertical de `raio_mm` por fora
    antes do shell (0 = desligado, canto vivo).

    O shell herda o fillet e o canto de dentro sai com `raio_mm - parede_mm`: com o
    raio até a parede, o de dentro fica vivo de novo, então é recusado. Também recusa
    raio que come metade do menor lado (`menor_lado_mm`).
    """
    if raio_mm == 0:
        return 0
    if raio_mm < 0:
        raise ValueError(f'RAIO_CANTO {raio_mm} mm negativo: use 0 para desligar')
    if raio_mm <= parede_mm:
        raise ValueError(f'RAIO_CANTO de {raio_mm} mm não passa da parede de {parede_mm} mm: '
                         'o canto de dentro sairia vivo; use 0 ou um raio maior que a parede')
    if menor_lado_mm is not None and raio_mm >= menor_lado_mm / 2:
        raise ValueError(f'RAIO_CANTO de {raio_mm} mm come metade do lado de '
                         f'{menor_lado_mm} mm')
    return raio_mm - parede_mm


def checar_raio_fundo(mm, raio_interno_mm=0):
    """Fillet do fundo de dentro (fundo × parede, fundo × divisória), em mm; 0 desliga.

    No canto arredondado (raio de dentro `raio_interno_mm`, de `checar_raio_canto`), o
    fillet do fundo corre ao longo do arco: só cabe menor que ele.
    """
    if mm == 0:
        return 0
    if mm < 0 or mm > RAIO_FUNDO_MAX:
        raise ValueError(f'RAIO_FUNDO {mm} mm fora de 0 a {RAIO_FUNDO_MAX} mm')
    if raio_interno_mm and mm >= raio_interno_mm:
        raise ValueError(f'RAIO_FUNDO de {mm} mm não cabe no canto de dentro de '
                         f'{round(raio_interno_mm, 2)} mm: aumente RAIO_CANTO ou diminua '
                         'RAIO_FUNDO')
    return mm


# cor embutida (F1): a segunda cor entra rente à superfície, num rebaixo da base com a
# mesma forma, em vez de ficar por cima; superfície lisa (o copo apoia, não junta sujeira)
ESTILOS_COR = ('relevo', 'embutido')
EMBUTIDO_CAMADAS = 4      # 4 x 0,12 = 0,48 mm
EMBUTIDO_MIN = 3          # 0,36 mm: menos que isso a cor de baixo aparece
EMBUTIDO_MAX = 5          # 0,60 mm: mais só aumenta as camadas com duas cores


def estilo_embutido(estilo):
    """True para ESTILO_COR = 'embutido', False para 'relevo'; recusa o resto."""
    if estilo not in ESTILOS_COR:
        raise ValueError(f'ESTILO_COR {estilo!r}: use um de {", ".join(ESTILOS_COR)}')
    return estilo == 'embutido'


def profundidade_embutido(camadas=EMBUTIDO_CAMADAS, espessura_mm=None, camada=CAMADA):
    """Profundidade do embutido em mm: `camadas` inteiras, de EMBUTIDO_MIN a EMBUTIDO_MAX.

    Com `espessura_mm` (a base), confere que sobram PELE_MIN_CAMADAS de piso embaixo.
    """
    if isinstance(camadas, bool) or not isinstance(camadas, int):
        raise ValueError(f'embutido de {camadas!r} camadas: use um número inteiro')
    if not EMBUTIDO_MIN <= camadas <= EMBUTIDO_MAX:
        raise ValueError(f'embutido de {camadas} camadas fora de {EMBUTIDO_MIN} a '
                         f'{EMBUTIDO_MAX} ({EMBUTIDO_MIN * camada:.2f} a '
                         f'{EMBUTIDO_MAX * camada:.2f} mm)')
    mm = round(camadas * camada, 4)
    if espessura_mm is not None and espessura_mm - mm < PELE_MIN_CAMADAS * camada - 1e-6:
        raise ValueError(f'embutido de {mm} mm deixa menos de {PELE_MIN_CAMADAS} camadas de '
                         f'piso na base de {espessura_mm} mm')
    return mm


# conferência visual (1d): de onde a câmera olha, nas coordenadas do MODELO (z = altura
# da peça), e qual eixo aponta para cima na imagem; não depende de o Fusion estar em
# Y ou Z para cima, ao contrário das vistas com nome do screenshot
VISTAS = {
    'cima': ((0, 0, 1), (0, 1, 0)),
    'baixo': ((0, 0, -1), (0, 1, 0)),
    'frente': ((0, -1, 0), (0, 0, 1)),
    'lado': ((1, 0, 0), (0, 0, 1)),
    'iso': ((1, -1, 1), (0, 0, 1)),
}


def juntar_caixas(caixas):
    """Caixa que contém todas: cada uma é (x0, y0, z0, x1, y1, z1)."""
    caixas = list(caixas)
    if not caixas:
        raise ValueError('nenhuma caixa para juntar')
    return tuple(min(c[i] for c in caixas) for i in range(3)) + \
        tuple(max(c[i] for c in caixas) for i in range(3, 6))


def _unit(v):
    norma = sum(x * x for x in v) ** 0.5
    if not norma:
        raise ValueError('vista sem direção')
    return [x / norma for x in v]


def _escalar(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cruz(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def camera_na_caixa(caixa, vista='cima', margem=1.2, aspecto=1.6):
    """Câmera ortográfica enquadrada em `caixa` = (x0, y0, z0, x1, y1, z1), qualquer unidade.

    Devolve dict(alvo, olho, cima, largura, altura): o alvo é o centro da caixa; o olho
    fica na direção de `vista` (nome de VISTAS ou vetor (x, y, z)); largura e altura
    são o recorte visível (`Camera.setExtents`), com a caixa projetada na tela mais
    `margem` de respiro (1,2 = 20%), na proporção `aspecto` do screenshot (800/500).
    """
    if margem < 1:
        raise ValueError(f'margem {margem} < 1 corta o detalhe na imagem')
    direcao, cima = VISTAS[vista] if isinstance(vista, str) else (vista, (0, 0, 1))
    d = _unit(direcao)
    if abs(_escalar(d, cima)) > 0.99:   # olhando ao longo do "cima"
        cima = (0, 1, 0) if abs(d[1]) < 0.99 else (1, 0, 0)
    direita = _unit(_cruz([-v for v in d], cima))
    cima = _unit(_cruz(direita, [-v for v in d]))
    cantos = [(x, y, z) for x in (caixa[0], caixa[3]) for y in (caixa[1], caixa[4])
              for z in (caixa[2], caixa[5])]

    def faixa(eixo):
        p = [_escalar(c, eixo) for c in cantos]
        return max(p) - min(p)

    alvo = tuple((caixa[i] + caixa[i + 3]) / 2 for i in range(3))
    altura = max(faixa(cima), faixa(direita) / aspecto, 1e-3) * margem
    raio = sum((caixa[i + 3] - caixa[i]) ** 2 for i in range(3)) ** 0.5 + altura
    olho = tuple(alvo[i] + d[i] * raio * 2 for i in range(3))
    return dict(alvo=alvo, olho=olho, cima=tuple(cima), largura=altura * aspecto,
                altura=altura)


def x_tangente(pontos, cy, raio):
    """x do centro de um círculo de `raio` na altura `cy`, à esquerda de `pontos`,
    encostando no mais próximo (argola tangente à primeira letra). Tudo em mm.

    Só conta ponto a menos de `raio` de `cy` na vertical: os outros nunca encostam.
    """
    xs = [x - (raio * raio - (y - cy) ** 2) ** 0.5 for x, y in pontos if abs(y - cy) < raio]
    if not xs:
        raise ValueError(f'nenhum ponto a menos de {raio} mm da altura {cy} mm')
    return min(xs)


# --- funções do Fusion ------------------------------------------------------

def documento_novo():
    """Documento novo, paramétrico, em mm. Devolve (app, des, root)."""
    app = adsk.core.Application.get()
    app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    des = adsk.fusion.Design.cast(app.activeProduct)
    des.designType = adsk.fusion.DesignTypes.ParametricDesignType
    des.fusionUnitsManager.distanceDisplayUnits = \
        adsk.fusion.DistanceUnits.MillimeterDistanceUnits
    return app, des, des.rootComponent


def colorir(body, hexcor):
    """Uma appearance `cor_#rrggbb` por cor, criada uma vez e reaproveitada."""
    des = adsk.fusion.Design.cast(body.parentComponent.parentDesign)
    nome = nome_da_cor(hexcor)
    a = des.appearances.itemByName(nome)
    if not a:
        app = adsk.core.Application.get()
        biblioteca, aparencia = APARENCIA_BASE
        modelo = app.materialLibraries.itemByName(biblioteca).appearances.itemByName(aparencia)
        a = des.appearances.addByCopy(modelo, nome)
        r, g, b = hex_para_rgb(hexcor)
        for p in a.appearanceProperties:
            if isinstance(p, adsk.core.ColorProperty) and \
               p.id in ('opaque_albedo', 'generic_diffuse'):
                p.value = adsk.core.Color.create(r, g, b, 255)
    body.appearance = a


def plano_em(root, expressao):
    """Plano de construção paralelo ao XY, à altura `expressao` ('base', '3 mm'...)."""
    pi = root.constructionPlanes.createInput()
    pi.setByOffset(root.xYConstructionPlane, adsk.core.ValueInput.createByString(expressao))
    return root.constructionPlanes.add(pi)


def perfil_por_area(sk, maior=True):
    """Perfil de maior (ou menor) área do sketch: placa com furo, anel entre dois contornos."""
    perfis = (sk.profiles.item(i) for i in range(sk.profiles.count))
    escolha = max if maior else min
    return escolha(perfis, key=lambda p: p.areaProperties().area)


def arestas_verticais(body):
    """Arestas retas verticais: mesmo x e y, z diferente.

    Sem a condição do z, a borda circular de um furo (início == fim) entra junto
    e o fillet falha.
    """
    arestas = adsk.core.ObjectCollection.create()
    for ed in body.edges:
        s, t = ed.startVertex.geometry, ed.endVertex.geometry
        if abs(s.x - t.x) < 1e-6 and abs(s.y - t.y) < 1e-6 and abs(s.z - t.z) > 1e-6:
            arestas.add(ed)
    return arestas


def arestas_de_baixo(body):
    """Arestas inteiras no plano da mesa (z = 0): contorno de fora e de furo."""
    arestas = adsk.core.ObjectCollection.create()
    for ed in body.edges:
        bb = ed.boundingBox
        if abs(bb.minPoint.z) < 1e-6 and abs(bb.maxPoint.z) < 1e-6:
            arestas.add(ed)
    return arestas


def chanfro_base(body, mm=CHANFRO_BASE, espessura_mm=None, face_na_mesa=False,
                 margem_mm=None):
    """Chanfra a aresta de baixo de `body` (a primeira camada sai esmagada e larga).

    Chame logo depois de criar a base e dos fillets verticais, antes das camadas
    de cor. Em caixa com shell, depois do shell (só o contorno de fora fica em z = 0).
    `mm = 0` não faz nada. Devolve a feature (ou None).

    Com `face_na_mesa` (F2), o chanfro vai nas arestas do TOPO: a face decorada é a
    que `kit.face_na_mesa()` deita na mesa no fim. Aí ele ocupa a faixa até a cor, e
    `margem_mm` (RECUO, MARGEM) tem de ser maior que ele, como no `acabamento_topo`.
    """
    if not checar_chanfro(mm, espessura_mm):
        return None
    if face_na_mesa and margem_mm is not None and mm >= margem_mm:
        raise ValueError(f'chanfro de {mm} mm na face que vai à mesa não cabe na margem de '
                         f'{margem_mm} mm até a cor: diminua CHANFRO_BASE ou aumente a margem')
    arestas = arestas_do_topo(body) if face_na_mesa else arestas_de_baixo(body)
    if arestas.count == 0:
        raise RuntimeError(f'{body.name}: nenhuma aresta em z = 0, o corpo não toca a mesa')
    feats = body.parentComponent.features.chamferFeatures
    ci = feats.createInput2()
    ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(
        arestas, adsk.core.ValueInput.createByString(f'{mm} mm'), True)
    return feats.add(ci)


def arestas_do_topo(body):
    """Arestas inteiras no plano de cima do corpo (z máximo): contorno, furo e rasgo."""
    z = body.boundingBox.maxPoint.z
    arestas = adsk.core.ObjectCollection.create()
    for ed in body.edges:
        bb = ed.boundingBox
        if abs(bb.minPoint.z - z) < 1e-6 and abs(bb.maxPoint.z - z) < 1e-6:
            arestas.add(ed)
    return arestas


def acabamento_topo(body, modo=ACABAMENTO_TOPO, mm=ACABAMENTO_MM, margem_mm=None,
                    espessura_mm=None, face_na_mesa=False):
    """Fillet ou chanfro nas arestas do topo de `body` (aresta viva corta e lasca).

    Chame depois do fillet vertical, do shell e de `chanfro_base`, e ANTES de
    qualquer relevo ou camada de cor por cima: depois, o relevo pode ficar
    pendurado sobre a curva. `margem_mm` é a distância da beira até o relevo e
    `espessura_mm`, a medida mais fina comida (ver `checar_acabamento`). 'nenhum' ou
    `mm = 0` não fazem nada. Devolve a feature (ou None).

    Com `face_na_mesa` (F2), vai nas arestas de BAIXO (z = 0), que `kit.face_na_mesa()`
    vira para cima no fim; ali não há cor, então `margem_mm` não conta. O topo, que vai
    à mesa, fica com o `chanfro_base(..., face_na_mesa=True)`: um em cada face, sem
    disputar aresta.
    """
    mm = checar_acabamento(modo, mm, None if face_na_mesa else margem_mm, espessura_mm)
    if not mm:
        return None
    arestas = arestas_de_baixo(body) if face_na_mesa else arestas_do_topo(body)
    if arestas.count == 0:
        raise RuntimeError(f'{body.name}: nenhuma aresta no topo para o acabamento')
    feats = body.parentComponent.features
    valor = adsk.core.ValueInput.createByString(f'{mm} mm')
    if modo == 'fillet':
        fi = feats.filletFeatures.createInput()
        fi.edgeSetInputs.addConstantRadiusEdgeSet(arestas, valor, True)
        return feats.filletFeatures.add(fi)
    ci = feats.chamferFeatures.createInput2()
    ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(arestas, valor, True)
    return feats.chamferFeatures.add(ci)


def chanfro_arestas(body, arestas, mm):
    """Chanfro de 45° (`mm` nas duas faces) só nas `arestas` dadas de `body`.

    Para o que `chanfro_base` e `acabamento_topo` não escolhem sozinhos: a entrada
    da aba de uma tampa (só o contorno de fora da ponta). `arestas` é lista ou
    ObjectCollection. `mm = 0` ou nenhuma aresta não fazem nada. Devolve a feature
    (ou None).
    """
    colecao = adsk.core.ObjectCollection.create()
    for ed in arestas:
        colecao.add(ed)
    if not mm or colecao.count == 0:
        return None
    feats = body.parentComponent.features.chamferFeatures
    ci = feats.createInput2()
    ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(
        colecao, adsk.core.ValueInput.createByString(f'{mm} mm'), True)
    return feats.add(ci)


def acabamento_arestas(body, arestas, modo=ACABAMENTO_TOPO, mm=ACABAMENTO_MM):
    """Fillet ou chanfro de topo (`modo`, `mm`, como `acabamento_topo`) só nas `arestas`.

    Para topo que `acabamento_topo` não pega inteiro: o plano de cima com parte coberta
    por outra cor (a barra do `letreiro_pe.py`, onde só o que não fica sob a face leva
    acabamento) ou abaixo do plano mais alto (divisória rebaixada do organizador
    empilhável). 'nenhum', `mm = 0` ou nenhuma aresta não fazem nada. Devolve a
    feature (ou None).
    """
    mm = checar_acabamento(modo, mm)
    colecao = adsk.core.ObjectCollection.create()
    for ed in arestas:
        colecao.add(ed)
    if not mm or colecao.count == 0:
        return None
    if modo == 'fillet':
        return _fillet(body, colecao, mm)
    return chanfro_arestas(body, colecao, mm)


def _fillet(body, arestas, mm):
    feats = body.parentComponent.features.filletFeatures
    fi = feats.createInput()
    fi.edgeSetInputs.addConstantRadiusEdgeSet(
        arestas, adsk.core.ValueInput.createByString(f'{mm} mm'), True)
    return feats.add(fi)


def fillet_cantos(body, mm):
    """Fillet de `mm` nas arestas verticais de `body` (bloco antes do shell: o shell
    herda e o canto de dentro sai com `mm - parede`). `mm = 0` não faz nada."""
    if not mm:
        return None
    arestas = arestas_verticais(body)
    if arestas.count == 0:
        raise RuntimeError(f'{body.name}: nenhuma aresta vertical para arredondar')
    return _fillet(body, arestas, mm)


def arestas_concavas(body):
    """Arestas de canto de DENTRO (côncavas e vivas): fundo × parede, divisória × parede.

    Aresta entre faces tangentes (emenda de um fillet) fica de fora. Côncava: um passo
    a partir do meio da aresta na direção n1 − n2 (normais das duas faces) cai dentro
    do corpo; na aresta de fora (convexa) cai fora.
    """
    arestas = adsk.core.ObjectCollection.create()
    dentro = adsk.fusion.PointContainment.PointInsidePointContainment
    for ed in body.edges:
        if ed.faces.count != 2:
            continue
        meio = ed.pointOnEdge
        n1, n2 = (f.evaluator.getNormalAtPoint(meio)[1] for f in ed.faces)
        if n1.dotProduct(n2) > 0.985:   # tangentes (< ~10 graus)
            continue
        passo = 0.01                    # cm
        p = adsk.core.Point3D.create(meio.x + passo * (n1.x - n2.x),
                                     meio.y + passo * (n1.y - n2.y),
                                     meio.z + passo * (n1.z - n2.z))
        if body.pointContainment(p) == dentro:
            arestas.add(ed)
    return arestas


def fillet_interno(body, mm):
    """Fillet de `mm` em todo canto de dentro de `body` (`arestas_concavas`): fundo da
    caixa, pé e junta das divisórias. Chame depois do shell e das divisórias e antes de
    `chanfro_base`. `mm = 0` não faz nada. Devolve a feature (ou None)."""
    if not mm:
        return None
    arestas = arestas_concavas(body)
    if arestas.count == 0:
        raise RuntimeError(f'{body.name}: nenhum canto de dentro para arredondar')
    return _fillet(body, arestas, mm)


def retangulo_arredondado(sk, centro, meia_c, meia_l, raio=0.0):
    """Retângulo centrado em `centro` = (x, y), meias medidas e raio de canto em mm,
    no sketch `sk`; `raio = 0` deixa o canto vivo. Devolve as linhas."""
    P = adsk.core.Point3D.create
    cx, cy = centro
    linhas = sk.sketchCurves.sketchLines.addCenterPointRectangle(
        P(cm(cx), cm(cy), 0), P(cm(cx + meia_c), cm(cy + meia_l), 0))
    if raio > 0:
        for i in range(4):
            a, b = linhas.item(i), linhas.item((i + 1) % 4)
            sk.sketchCurves.sketchArcs.addFillet(
                a, a.endSketchPoint.geometry, b, b.startSketchPoint.geometry, cm(raio))
    return linhas


def _parametro_embutido(comp, profundidade_camadas):
    """User Parameter `embutido` (`N * camada`), criado na primeira chamada. Devolve os mm."""
    mm = profundidade_embutido(profundidade_camadas)
    up = adsk.fusion.Design.cast(comp.parentDesign).userParameters
    expr = f'{profundidade_camadas} * camada' if up.itemByName('camada') else f'{mm} mm'
    par = up.itemByName('embutido')
    if par is None:
        up.add('embutido', adsk.core.ValueInput.createByString(expr), 'mm', 'cor embutida')
    elif abs(par.value * 10 - mm) > 1e-6:
        raise ValueError(f'parâmetro embutido já vale {par.value * 10:.2f} mm, não {mm} mm')
    return mm


def embutir(corpo_base, perfis, profundidade_camadas=EMBUTIDO_CAMADAS):
    """Cor embutida rente ao topo de `corpo_base`: rebaixo com a forma de `perfis` e corpo
    novo da outra cor preenchendo, os dois com `profundidade_camadas` x camada.

    `perfis` (perfil, SketchText ou ObjectCollection) fica num sketch no plano do topo
    da base, como o do relevo. O corpo novo desce do topo; a base é cortada por ele
    (Combine, mantendo a ferramenta): encostam face a face, sem sobrepor, e a validação
    1c não acusa interferência. A altura é o User Parameter `embutido` (`N * camada`),
    criado aqui na primeira chamada. Chame DEPOIS de `acabamento_topo`, e com o perfil
    fora da curva do fillet: se o embutido passar da parte plana do topo, o volume
    cortado fica menor que o do corpo novo e o kit para com erro.

    Devolve a ExtrudeFeature do corpo novo: nomeie e colora `feature.bodies` (uma
    letra por corpo), como no relevo.
    """
    comp = corpo_base.parentComponent
    _parametro_embutido(comp, profundidade_camadas)
    z_topo = corpo_base.boundingBox.maxPoint.z
    vol_antes = corpo_base.volume
    op = adsk.fusion.FeatureOperations
    ext = comp.features.extrudeFeatures
    ei = ext.createInput(perfis, op.NewBodyFeatureOperation)
    ei.setDistanceExtent(False, adsk.core.ValueInput.createByString('-embutido'))
    novo = ext.add(ei)
    ferramentas = adsk.core.ObjectCollection.create()
    vol_novo = 0.0
    for b in novo.bodies:
        if abs(b.boundingBox.maxPoint.z - z_topo) > 1e-6:
            raise RuntimeError(f'embutido com topo em z = {b.boundingBox.maxPoint.z * 10:.3f} mm'
                               f', fora do topo da base ({z_topo * 10:.3f} mm): ponha o sketch '
                               'no plano do topo')
        ferramentas.add(b)
        vol_novo += b.volume
    comb = comp.features.combineFeatures
    ci = comb.createInput(corpo_base, ferramentas)
    ci.operation = op.CutFeatureOperation
    ci.isKeepToolBodies = True
    comb.add(ci)
    cortado = vol_antes - corpo_base.volume
    if abs(cortado - vol_novo) > 1e-4 * vol_novo + 1e-6:
        raise RuntimeError(f'embutido de {vol_novo * 1000:.2f} mm³ cortou só {cortado * 1000:.2f}'
                           f' mm³ de {corpo_base.name}: passa da parte plana do topo (curva do '
                           'acabamento ou beira); aumente a margem até a borda')
    return novo


# face na mesa (F2): a face decorada sai virada para a placa texturizada, com o fosco da
# placa e a cor nas primeiras camadas. O modelo é feito como sempre (base de 0 a `base`,
# cor embutida no topo) e no fim gira 180° em torno de Y e sobe `base`: a cor fica de
# 0 a N × camada e a base por cima. Girar = espelhar em XY + espelhar em YZ: o texto sai
# espelhado visto de cima e certo para quem tira a peça da mesa e a vira.
TRACO_MESA_MIN = 1.0      # mm: linha mais fina na primeira camada descola da placa


def estilo_da_face(estilo, face_na_mesa):
    """ESTILO_COR efetivo: com FACE_NA_MESA a cor vai sempre embutida.

    Em relevo, a cor viraria a primeira camada e a base, por cima, ficaria apoiada só
    nas letras, impressa no ar. Recusa estilo desconhecido como `estilo_embutido`.
    """
    estilo_embutido(estilo)
    return 'embutido' if face_na_mesa else estilo


def aviso_face_na_mesa(face_na_mesa, fonte, *alturas_mm):
    """Aviso quando o traço estimado (`traco_estimado`) do menor texto fica abaixo de
    TRACO_MESA_MIN com a face na mesa, ou None. Altura None (texto desligado) não conta.
    """
    alturas = [a for a in alturas_mm if a]
    if not face_na_mesa or not alturas:
        return None
    alt = min(alturas)
    traco = traco_estimado(fonte, alt)
    if traco >= TRACO_MESA_MIN:
        return None
    return (f'{fonte} a {alt:.1f} mm tem traço de ~{traco:.2f} mm: com a face na mesa a '
            f'letra é a primeira camada, e linha abaixo de {TRACO_MESA_MIN:.0f} mm descola '
            'da placa; aumente o texto ou use fonte mais grossa (Arial Black)')


def face_na_mesa(root, corpos=None, altura='base'):
    """Vira a peça pronta com a face decorada para a mesa: gira `corpos` (todos os da
    raiz, por padrão) 180° em torno do eixo Y e sobe `altura`, a expressão do topo antes
    de girar ('base' com a cor embutida). Duas features Move no histórico: mudar `base`
    no Fusion acompanha.

    Chame no fim, depois de nomear e colorir. Confere que o fundo voltou a z = 0 e que a
    cor encosta na mesa. Devolve as features.
    """
    VI = adsk.core.ValueInput
    corpos = list(corpos) if corpos is not None else list(root.bRepBodies)
    if not corpos:
        raise RuntimeError('face_na_mesa sem corpos para virar')
    colecao = adsk.core.ObjectCollection.create()
    for b in corpos:
        colecao.add(b)
    topo = max(b.boundingBox.maxPoint.z for b in corpos)
    moves = root.features.moveFeatures
    try:
        gira = moves.createInput2(colecao)
        gira.defineAsRotate(root.yConstructionAxis, VI.createByString('180 deg'))
        feats = [moves.add(gira)]
        sobe = moves.createInput2(colecao)
        sobe.defineAsTranslateXYZ(VI.createByReal(0), VI.createByReal(0),
                                  VI.createByString(altura), True)
        feats.append(moves.add(sobe))
    except AttributeError:      # Fusion antigo, sem createInput2: matriz fixa
        m = adsk.core.Matrix3D.create()
        m.setToRotation(math.pi, adsk.core.Vector3D.create(0, 1, 0),
                        adsk.core.Point3D.create(0, 0, 0))
        m.translation = adsk.core.Vector3D.create(0, 0, topo)
        feats = [moves.add(moves.createInput(colecao, m))]
    z0 = min(b.boundingBox.minPoint.z for b in corpos)
    z1 = max(b.boundingBox.maxPoint.z for b in corpos)
    if abs(z0) > 1e-6 or abs(z1 - topo) > 1e-6:
        raise RuntimeError(f'face_na_mesa: peça foi para z {z0 * 10:.3f} a {z1 * 10:.3f} mm; '
                           f'confira `altura` ({altura!r}) contra o topo de {topo * 10:.3f} mm')
    return feats


def _fonte_no_input(ti, fonte, espacamento=0.0):
    """Fonte, negrito (' Bold' no fim do nome) e espaçamento em % no SketchTextInput."""
    nome, negrito = fonte_e_estilo(fonte)
    ti.fontName = nome
    if negrito:
        ti.textStyle = adsk.fusion.TextStyles.TextStyleBold
    if espacamento:
        ti.definition.characterSpacing = checar_espacamento(espacamento)


def texto_que_cabe(sk, texto, area, fonte, prop_max=PROP_TEXTO, espacamento=0.0):
    """Texto dentro de `area` = (x0, y0, x1, y1) em mm, centrado pela forma real.

    Começa com a letra em `prop_max` da altura livre e encolhe até a bounding box
    caber nos DOIS eixos (acento e descendente contam). Depois desloca o texto
    pela diferença entre o centro da bounding box e o centro da área, para ficar
    centrado no olho, e não pela linha de base da fonte. Quebra de linha só com
    `\\n` explícito ('Felipe & Ana\\n12.12.2026'): as linhas saem centradas uma
    sobre a outra, e o conjunto é medido e encolhido nos dois eixos, com a letra
    partindo de `prop_max` da altura livre dividida pelas linhas. A caixa do
    `setAsMultiLine` é larga para o Fusion não quebrar sozinho no espaço, e não
    limita nada; tudo é medido na bounding box.

    `fonte` aceita ' Bold' no fim ('Comic Sans MS Bold', ver FONTES_ESTILO) e
    `espacamento` abre (ou fecha, negativo) o espaço entre as letras, em % do
    characterSpacing do Fusion: nome curto em letra grande fica melhor com 5 a 15.
    O texto mais largo encolhe junto, porque a medida é a da bounding box.

    Devolve dict(texto, altura_mm, bbox_mm, folga_mm, traco_mm, aviso): `altura_mm`
    é a altura nominal da fonte; `folga_mm` é a menor sobra até a borda da área
    (>= 0); `traco_mm` é a perna estimada da letra e `aviso`, o texto de
    `aviso_traco()` (None se o traço passa de 0,8 mm).
    """
    P = adsk.core.Point3D.create
    x0, y0, x1, y1 = area
    livre_l, livre_a = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    linhas = linhas_texto(texto) if '\n' in texto else [texto]
    texto = '\n'.join(linhas)

    def criar(alt, dx=0.0, dy=0.0):
        # caixa larga de propósito: estreita, o Fusion quebra a linha no espaço
        # ("Maria Clara" vira duas linhas) e o tamanho passa a depender da quebra
        meia_l = max(livre_l, 2 * alt * max(len(linha) for linha in linhas)) / 2
        meia_a = max(livre_a, 1.5 * alt * len(linhas)) / 2
        ti = sk.sketchTexts.createInput2(texto, cm(alt))
        ti.setAsMultiLine(P(cm(cx + dx - meia_l), cm(cy + dy - meia_a), 0),
                          P(cm(cx + dx + meia_l), cm(cy + dy + meia_a), 0),
                          adsk.core.HorizontalAlignments.CenterHorizontalAlignment,
                          adsk.core.VerticalAlignments.MiddleVerticalAlignment, 0)
        _fonte_no_input(ti, fonte, espacamento)
        st = sk.sketchTexts.add(ti)
        bb = st.boundingBox
        return st, (bb.minPoint.x * 10, bb.minPoint.y * 10, bb.maxPoint.x * 10, bb.maxPoint.y * 10)

    alt = altura_inicial(livre_a, prop_max, len(linhas))
    for _ in range(10):
        st, bb = criar(alt)
        fator = fator_texto(bb[2] - bb[0], bb[3] - bb[1], livre_l, livre_a)
        if fator >= 1 - 1e-3:
            break
        st.deleteMe()
        alt *= fator * 0.97
    else:
        raise RuntimeError('texto não coube depois de 10 tentativas')

    dx, dy = cx - (bb[0] + bb[2]) / 2, cy - (bb[1] + bb[3]) / 2
    if abs(dx) > 0.05 or abs(dy) > 0.05:
        st.deleteMe()
        st, bb = criar(alt, dx, dy)
    folga = min(folgas_texto(bb, area))
    if folga < -1e-2:
        raise RuntimeError(f'texto passou {-folga:.2f} mm da área livre depois de centrar')
    return dict(texto=st, altura_mm=alt,
                bbox_mm=[round(bb[2] - bb[0], 2), round(bb[3] - bb[1], 2)],
                folga_mm=round(max(folga, 0.0), 2),
                traco_mm=round(traco_estimado(fonte, alt), 2), aviso=aviso_traco(fonte, alt))


def caixa_dos_corpos(root, prefixo=''):
    """Bounding box, em cm, dos corpos cujo nome começa com `prefixo` ('slot2_texto')."""
    caixas = []
    for b in root.bRepBodies:
        if b.name.startswith(prefixo):
            bb = b.boundingBox
            caixas.append((bb.minPoint.x, bb.minPoint.y, bb.minPoint.z,
                           bb.maxPoint.x, bb.maxPoint.y, bb.maxPoint.z))
    if not caixas:
        raise ValueError(f'nenhum corpo começa com {prefixo!r}')
    return juntar_caixas(caixas)


def enquadrar(caixa, vista='cima', margem=1.2, aspecto=1.6):
    """Aplica `camera_na_caixa()` (caixa em cm) na viewport ativa."""
    c = camera_na_caixa(caixa, vista, margem, aspecto)
    P, V = adsk.core.Point3D.create, adsk.core.Vector3D.create
    vp = adsk.core.Application.get().activeViewport
    cam = vp.camera
    cam.cameraType = adsk.core.CameraTypes.OrthographicCameraType
    cam.isSmoothTransition = False
    cam.isFitView = False
    cam.target, cam.eye, cam.upVector = P(*c['alvo']), P(*c['olho']), V(*c['cima'])
    cam.setExtents(c['largura'], c['altura'])
    vp.camera = cam
    vp.refresh()


def zoom_no_detalhe(root, prefixo='', vista='cima', margem=1.2):
    """Põe a câmera nos corpos de `prefixo` (texto, menor detalhe) para o screenshot.

    Depois tire o screenshot com `direction: "current"` e 800 x 500. Vista com nome
    (`front`, `back`) gira a câmera mas mantém o zoom: rode `fit()` antes dela.
    Câmera não é geometria, o documento não muda. Devolve a caixa enquadrada em mm.
    """
    caixa = caixa_dos_corpos(root, prefixo)
    enquadrar(caixa, vista, margem)
    return [round(v * 10, 2) for v in caixa]


def vista_em_corte(root, prefixo='', eixo='x', margem=1.15):
    """Corta ao meio os corpos de `prefixo` com uma section analysis e enquadra o corte.

    Para peça oca (caixa, vaso, organizador): mostra parede, piso e aba sem mexer na
    geometria, porque a análise não entra na timeline. O plano é perpendicular a
    `eixo` ('x' ou 'y') no meio da caixa dos corpos; fica a metade do lado negativo,
    vista de frente para o corte e de cima. Tire o screenshot com `direction:
    "current"` e apague com `vista_em_corte_fim()` (ou `deleteMe()`) logo depois,
    para o documento terminar como estava. Devolve a SectionAnalysis.
    """
    planos = {'x': root.yZConstructionPlane, 'y': root.xZConstructionPlane}
    i = 'xy'.index(eixo)
    caixa = caixa_dos_corpos(root, prefixo)
    meio = (caixa[i] + caixa[i + 3]) / 2
    sa = adsk.fusion.Design.cast(root.parentDesign).analyses.sectionAnalyses
    corte = sa.add(sa.createInput(planos[eixo], meio))
    metade = list(caixa)
    metade[i + 3] = meio
    vista = (1, -0.6, 0.8) if eixo == 'x' else (0.6, 1, 0.8)
    enquadrar(metade, vista, margem)
    return corte


def vista_em_corte_fim(root):
    """Apaga toda section analysis e volta a câmera à peça inteira."""
    sa = adsk.fusion.Design.cast(root.parentDesign).analyses.sectionAnalyses
    for k in reversed(range(sa.count)):
        sa.item(k).deleteMe()
    adsk.core.Application.get().activeViewport.fit()



def contorno_offset(root, perfis, offset_mm, raio_canto=0.0):
    """Sketch novo, no plano da mesa, com o contorno de fora de `perfis` deslocado
    `offset_mm` (> 0 para fora, < 0 para dentro). Devolve (sketch, pontos).

    `perfis`: perfil, SketchText ou ObjectCollection. Vira um corpo provisório; o
    contorno de fora do fundo de cada corpo é projetado e deslocado (o miolo de o, a,
    e fica de fora: vira base junto). O offset do Fusion estica as curvas no canto
    agudo (ponta do e vira espinho): `raio_canto` arredonda antes os cantos verticais
    vivos. Offset para fora e depois para dentro fecha fresta estreita (pernas do A).
    `pontos` são (x, y) em mm amostrados no contorno de fora, antes do offset, para
    posicionar o que encosta nele (argola). Corpo e curvas projetadas são removidos.
    """
    P = adsk.core.Point3D.create
    tmp = root.features.extrudeFeatures.addSimple(
        perfis, adsk.core.ValueInput.createByString('1 mm'),
        adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    corpos = list(tmp.bodies)
    if raio_canto:
        vivas = adsk.core.ObjectCollection.create()
        for corpo in corpos:
            for ed in arestas_verticais(corpo):
                meio = ed.pointOnEdge
                n = [f.evaluator.getNormalAtPoint(meio)[1] for f in ed.faces]
                if len(n) == 2 and n[0].dotProduct(n[1]) < 0.985:   # > ~10 graus
                    vivas.add(ed)
        if vivas.count:
            fi = root.features.filletFeatures.createInput()
            fi.edgeSetInputs.addConstantRadiusEdgeSet(
                vivas, adsk.core.ValueInput.createByString(f'{raio_canto} mm'), True)
            root.features.filletFeatures.add(fi)
    sk = root.sketches.add(root.xYConstructionPlane)
    lacos, pontos = [], []
    for corpo in corpos:
        fundo = next(f for f in corpo.faces
                     if f.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType
                     and abs(f.boundingBox.maxPoint.z) < 1e-6)
        col = adsk.core.ObjectCollection.create()
        for ed in next(lp for lp in fundo.loops if lp.isOuter).edges:
            ev = ed.evaluator
            _, t0, t1 = ev.getParameterExtents()
            _, pts = ev.getStrokes(t0, t1, cm(0.05))
            # reta vem só com as pontas: adensa a cada ~0,2 mm
            for a, b in zip(pts, pts[1:], strict=False):
                k = max(1, int(a.distanceTo(b) * 10 / 0.2))
                pontos += [((a.x + (b.x - a.x) * j / k) * 10, (a.y + (b.y - a.y) * j / k) * 10)
                           for j in range(k + 1)]
            for e in sk.project(ed):
                col.add(e)
        bb = fundo.boundingBox
        lado = (P(bb.minPoint.x - 1, bb.minPoint.y - 1, 0) if offset_mm > 0
                else fundo.pointOnFace)
        lacos.append((col, P(lado.x, lado.y, 0)))
    for col, lado in lacos:
        sk.offset(col, lado, cm(abs(offset_mm)))
    for col, _ in lacos:
        for e in list(col):
            e.deleteMe()
    for corpo in corpos:
        root.features.removeFeatures.add(corpo)
    return sk, pontos


def _faces_de_fora(corpo):
    """Faces laterais do contorno de fora de um corpo extrudado (sem as do miolo)."""
    z0 = corpo.boundingBox.minPoint.z
    fundo = next(f for f in corpo.faces
                 if f.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType
                 and abs(f.boundingBox.maxPoint.z - z0) < 1e-6)
    faces, vistas = [], set()
    for ed in next(lp for lp in fundo.loops if lp.isOuter).edges:
        for f in ed.faces:
            if f != fundo and f.tempId not in vistas:
                vistas.add(f.tempId)
                faces.append(f)
    return faces


def contorno_texto(root, texto, area, fonte, z, altura, mm=CONTORNO_MM, prop_max=PROP_TEXTO,
                   espacamento=0.0):
    """Contorno (outline) do texto: corpos novos com o perfil das letras deslocado `mm`
    para fora, de `z` a `z + altura` (expressões de User Parameter, 'base', 'contorno').

    Texto claro em base clara some; o contorno escuro por baixo das letras resolve sem
    trocar a paleta. O mesmo texto (`texto`, `area`, `fonte`, `prop_max`, `espacamento`
    iguais aos de `texto_que_cabe()`) é extrudado de `z` a `z + altura`, e as faces do
    contorno de fora de cada letra andam `mm` para fora (`offsetFacesFeatures`); as
    letras vizinhas, que passam a se sobrepor, viram um corpo só. O texto de verdade
    vai num plano em `z + altura` e fica inteiro apoiado no contorno. O miolo do o, do
    a e do e não encolhe: fica com a cor da base, como sem contorno.

    Pelo sólido, e não pelo offset de sketch (`contorno_offset()`): no sketch, letra de
    spline vizinha de outra (o m de 'Bem-vindo' em Arial Black a 16 mm) fica sem perfil,
    calada. Letra cujo offset falha mesmo assim tenta com 0,1 mm a menos, até
    CONTORNO_MIN; abaixo disso, para com erro.

    Devolve dict(corpos, mm, aviso): os corpos (palavras longe uma da outra ficam
    separadas), o menor contorno que saiu e o aviso quando ele saiu mais fino que o
    pedido (None se não). `mm = 0` não cria nada (corpos = []).
    """
    if not checar_contorno(mm):
        return dict(corpos=[], mm=0, aviso=None)
    VI = adsk.core.ValueInput
    feats = root.features
    antes = {b.entityToken for b in root.bRepBodies}
    sk = root.sketches.add(root.xYConstructionPlane)
    guia = texto_que_cabe(sk, texto, area, fonte, prop_max, espacamento)
    ei = feats.extrudeFeatures.createInput(
        guia['texto'], adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    ei.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString(altura)),
                        adsk.fusion.ExtentDirections.PositiveExtentDirection)
    ei.startExtent = adsk.fusion.OffsetStartDefinition.create(VI.createByString(z))
    letras = list(feats.extrudeFeatures.add(ei).bodies)
    sk.isVisible = False
    menor = mm
    for corpo in letras:
        faces, tentado, falha = _faces_de_fora(corpo), mm, None
        while tentado >= CONTORNO_MIN - 1e-9:
            try:
                feats.offsetFacesFeatures.add(feats.offsetFacesFeatures.createInput(
                    faces, VI.createByString(f'{tentado} mm')))
                break
            except RuntimeError as erro:     # 'OffsetFaces / Compute Failed'
                falha = str(erro)
                tentado = round(tentado - 0.1, 2)
        else:
            raise RuntimeError(f'contorno do texto falhou de {mm} a {CONTORNO_MIN} mm '
                               f'({falha}): troque a fonte (Arial Black) ou desligue '
                               'CONTORNO_MM')
        menor = min(menor, tentado)
    if len(letras) > 1:
        ferramentas = adsk.core.ObjectCollection.create()
        for corpo in letras[1:]:
            ferramentas.add(corpo)
        ci = feats.combineFeatures.createInput(letras[0], ferramentas)
        ci.operation = adsk.fusion.FeatureOperations.JoinFeatureOperation
        feats.combineFeatures.add(ci)
    corpos = [b for b in root.bRepBodies if b.entityToken not in antes]
    aviso = (None if menor == mm else
             f'contorno saiu com {menor} mm em alguma letra, não {mm}: o offset do Fusion '
             'falhou acima disso')
    return dict(corpos=corpos, mm=menor, aviso=aviso)


# --- encaixes prontos (F9) --------------------------------------------------
# Ímã, porca, inserto a quente, furo escareado, pendurador e pino de alinhamento
# numa linha cada. As medidas são puras e testadas; as funções do Fusion só
# desenham o que elas devolvem. Folgas de `fdm-a1.md`, alturas em camadas inteiras.
# A camada da pausa conta a primeira camada de 2 × camada, que `scripts/perfis.py`
# grava no projeto (`initial_layer_print_height`).

FOLGA_INSERTO = 0.15      # por lado: ímã e porca (fdm-a1.md: 0,1 a 0,2 mm)
FOLGA_JUSTA = 0.2         # por lado: pino no furo, cabeça de parafuso
FOLGA_DESLIZANTE = 0.4    # por lado: parafuso que corre na fenda do pendurador
FOLGA_FURO = 0.2          # a mais no diâmetro do parafuso: furo impresso sai menor
PRIMEIRA_CAMADA = 2 * CAMADA
PELE_MIN_CAMADAS = 5      # piso ou teto em volta do encaixe: 0,6 mm, o piso prático
IMAS = {'6x3': (6.0, 3.0), '8x2': (8.0, 2.0), '10x3': (10.0, 3.0)}   # Ø × altura
PORCAS = {'M3': (3.0, 5.5, 2.4), 'M4': (4.0, 7.0, 3.2)}   # rosca, chave, altura (ISO 4032)
INSERTOS_QUENTE = {'M3': (4.0, 5.7), 'M4': (5.6, 8.1)}    # furo × comprimento do inserto
SOBRA_INSERTO_MM = 1.0    # fundo além do inserto: o plástico derretido escorre para lá
CHATO_PINO = 0.7          # face plana do pino a 0,7 × raio do centro: só entra de um jeito


def camadas_acima(mm, camada=CAMADA):
    """Camadas inteiras que cobrem `mm`, arredondando para cima (tolera erro de float)."""
    if mm < 0:
        raise ValueError(f'medida negativa: {mm} mm')
    n = mm / camada
    return round(n) if abs(n - round(n)) < 1e-6 else int(n) + 1


def _mm(camadas):
    return round(camadas * CAMADA, 2)


def _camadas_da_peca(espessura_mm):
    n = espessura_mm / CAMADA
    if espessura_mm <= 0 or abs(n - round(n)) > 1e-3:
        raise ValueError(f'espessura de {espessura_mm} mm fora de múltiplo de {CAMADA} mm')
    return round(n)


def camada_da_pausa(z_mm, camada=CAMADA, primeira=PRIMEIRA_CAMADA):
    """Número da camada (1 = a da mesa) que começa em `z_mm`: a pausa vem antes dela.

    A camada 1 tem `primeira` mm; as outras, `camada`. A camada k (k >= 2) vai de
    `primeira + (k - 2) * camada` até uma camada acima.
    """
    k = (z_mm - primeira) / camada + 2
    if z_mm < primeira - 1e-6 or abs(k - round(k)) > 1e-6:
        raise ValueError(f'z = {z_mm} mm não é o começo de uma camada')
    return round(k)


def furo_passante(parafuso_mm):
    """Diâmetro do furo para o parafuso passar: folga justa dos dois lados + FOLGA_FURO."""
    return round(parafuso_mm + 2 * FOLGA_JUSTA + FOLGA_FURO, 2)


def _pele(espessura_mm, total, z0, z1, piso, teto, oque):
    falta = [nome for nome, camadas, conta in (('piso', z0, piso), ('teto', total - z1, teto))
             if conta and camadas < PELE_MIN_CAMADAS]
    if falta:
        precisa = _mm(z1 - z0 + PELE_MIN_CAMADAS * (piso + teto))
        raise ValueError(f'{oque} não cabe em {espessura_mm} mm: {" e ".join(falta)} abaixo de '
                         f'{PELE_MIN_CAMADAS} camadas; a peça precisa de {precisa} mm')


def medidas_ima(ima='6x3', espessura_mm=3.6, modo='topo', piso_camadas=PELE_MIN_CAMADAS,
                folga=FOLGA_INSERTO, base_mm=0.0):
    """Bolsão de ímã de neodímio numa peça de `espessura_mm` apoiada em `base_mm`.

    `modo`: 'topo' abre na face de cima e 'fundo' na face da mesa (o ímã entra
    depois, por pressão ou com cola); 'embutido' fecha o ímã dentro da peça, com
    `piso_camadas` embaixo, e pede uma pausa na impressão. O bolsão tem uma camada
    a mais que o ímã: o bico não arrasta nele. Devolve dict com diâmetro,
    profundidade, `z_mm` (absoluto), `pausa_camada` (só no embutido) e `mensagem`.
    """
    if ima not in IMAS:
        raise ValueError(f'ímã {ima!r} fora da tabela {sorted(IMAS)}')
    if modo not in ('topo', 'fundo', 'embutido'):
        raise ValueError(f'modo {modo!r}: use topo, fundo ou embutido')
    if not 0.1 <= folga <= 0.2:
        raise ValueError(f'folga de {folga} mm fora da faixa de inserto (0,1 a 0,2 mm)')
    diam, alt = IMAS[ima]
    total = _camadas_da_peca(espessura_mm)
    prof = camadas_acima(alt) + 1
    z0 = {'topo': total - prof, 'fundo': 0, 'embutido': piso_camadas}[modo]
    z1 = z0 + prof
    _pele(espessura_mm, total, z0, z1, modo != 'fundo', modo != 'topo', f'ímã {ima} ({modo})')
    zs = (round(base_mm + _mm(z0), 2), round(base_mm + _mm(z1), 2))
    pausa = camada_da_pausa(zs[1]) if modo == 'embutido' else None
    if pausa:
        mensagem = (f'pausa na camada {pausa} (começa em z = {zs[1]:.2f} mm; a régua do Bambu '
                    f'Studio mostra {zs[1] + CAMADA:.2f} mm): ponha o ímã {ima} no bolsão, '
                    'todos com o mesmo polo para cima, e continue')
    else:
        mensagem = f'ímã {ima} entra depois de impresso, pela face de {modo}: pressão ou cola'
    return dict(ima=ima, modo=modo, diametro_mm=round(diam + 2 * folga, 2),
                profundidade_camadas=prof, profundidade_mm=_mm(prof), z_mm=zs,
                pausa_camada=pausa, mensagem=mensagem)


def medidas_porca(rosca='M3', espessura_mm=6.0, tipo='porca', face=None, folga=FOLGA_INSERTO,
                  base_mm=0.0):
    """Encaixe de porca sextavada ('porca') ou de inserto roscado a quente ('quente').

    Porca: sextavado com `folga` por lado, aberto na `face` ('fundo' por padrão: a
    porca entra por baixo e o parafuso vem de cima) e furo passante para o parafuso.
    Inserto a quente: furo do diâmetro do inserto, sem folga (o aperto é que segura),
    aberto em 'topo' por padrão, com SOBRA_INSERTO_MM de fundo. `raio_mm` é o raio
    do círculo que passa pelos cantos do sextavado (ou o raio do furo).
    """
    tabela = PORCAS if tipo == 'porca' else INSERTOS_QUENTE if tipo == 'quente' else None
    if tabela is None:
        raise ValueError(f'tipo {tipo!r}: use porca ou quente')
    if rosca not in tabela:
        raise ValueError(f'rosca {rosca!r} fora da tabela {sorted(tabela)}')
    face = face or ('fundo' if tipo == 'porca' else 'topo')
    if face not in ('topo', 'fundo'):
        raise ValueError(f'face {face!r}: use topo ou fundo')
    total = _camadas_da_peca(espessura_mm)
    if tipo == 'porca':
        d, chave, alt = PORCAS[rosca]
        medida = round(chave + 2 * folga, 2)
        raio = round(medida / 3 ** 0.5, 3)
        prof = camadas_acima(alt + folga)
        passante = furo_passante(d)
    else:
        medida, comprimento = INSERTOS_QUENTE[rosca]
        raio = medida / 2
        prof = camadas_acima(comprimento + SOBRA_INSERTO_MM)
        passante = None
    z0 = 0 if face == 'fundo' else total - prof
    z1 = z0 + prof
    _pele(espessura_mm, total, z0, z1, face == 'topo', face == 'fundo', f'{tipo} {rosca}')
    return dict(tipo=tipo, rosca=rosca, face=face,
                forma='sextavado' if tipo == 'porca' else 'circulo', medida_mm=medida,
                raio_mm=raio, profundidade_camadas=prof, profundidade_mm=_mm(prof),
                z_mm=(round(base_mm + _mm(z0), 2), round(base_mm + _mm(z1), 2)),
                passante_mm=passante)


def medidas_escareado(parafuso_mm=4.0, espessura_mm=4.8, cabeca_mm=None):
    """Furo passante com escareado de 90° para parafuso de cabeça chata.

    Cabeça padrão: 2 × o parafuso (parafuso de madeira de 4 mm tem cabeça de ~8 mm),
    mais folga justa dos dois lados. O escareado é um chanfro de 45° na borda do furo,
    e sobra pelo menos PELE_MIN_CAMADAS de parede reta embaixo dele.
    """
    furo = furo_passante(parafuso_mm)
    cabeca = round((cabeca_mm or 2 * parafuso_mm) + 2 * FOLGA_JUSTA, 2)
    if cabeca <= furo:
        raise ValueError(f'cabeça de {cabeca} mm não passa do furo de {furo} mm')
    prof = round((cabeca - furo) / 2, 2)
    _camadas_da_peca(espessura_mm)
    if espessura_mm - prof < PELE_MIN_CAMADAS * CAMADA - 1e-6:
        raise ValueError(f'escareado de {prof} mm come a peça de {espessura_mm} mm: precisa de '
                         f'{round(prof + PELE_MIN_CAMADAS * CAMADA, 2)} mm')
    return dict(furo_mm=furo, cabeca_mm=cabeca, escareado_mm=prof)


def medidas_pendurador(parafuso_mm=4.0, cabeca_mm=8.0, cabeca_alt_mm=2.8, espessura_mm=6.0,
                       curso_mm=None, aba_camadas=10):
    """Buraco de fechadura atrás da placa (face da mesa): a cabeça entra pelo círculo e
    corre para cima (+y) pelo canal, presa pela aba.

    De z = 0 até a aba: círculo de entrada + fenda da haste. Acima, até a altura da
    cabeça com folga: círculo + canal da largura da cabeça. O teto do canal é ponte
    (até ~20 mm a A1 resolve). `curso_mm` padrão: o diâmetro de entrada.
    """
    fenda = round(parafuso_mm + 2 * FOLGA_DESLIZANTE, 2)
    entrada = round(cabeca_mm + 2 * FOLGA_DESLIZANTE, 2)
    if entrada <= fenda:
        raise ValueError(f'cabeça de {cabeca_mm} mm não é maior que a haste de {parafuso_mm} mm')
    if aba_camadas < PELE_MIN_CAMADAS:
        raise ValueError(f'aba de {aba_camadas} camadas fina demais para segurar a cabeça')
    canal = camadas_acima(cabeca_alt_mm + 2 * FOLGA_JUSTA)
    total = _camadas_da_peca(espessura_mm)
    _pele(espessura_mm, total, 0, aba_camadas + canal, False, True, 'pendurador')
    return dict(fenda_mm=fenda, entrada_mm=entrada, curso_mm=round(curso_mm or entrada, 2),
                aba_camadas=aba_camadas, canal_camadas=canal,
                z_mm=(0.0, _mm(aba_camadas), _mm(aba_camadas + canal)))


def medidas_pino(diametro_mm=6.0, altura_mm=None, folga=FOLGA_JUSTA, espessura_mm=None):
    """Pino de alinhamento em D (uma face plana: só entra de um jeito) e o furo que o recebe.

    Altura padrão 1,5 × o diâmetro (fdm-a1.md). O furo tem `folga` por lado, inclusive
    na face plana, e uma camada a mais de fundo. Com `espessura_mm`, confere se o
    furo cabe na outra peça.
    """
    if diametro_mm < 3:
        raise ValueError(f'pino de {diametro_mm} mm: abaixo de 3 mm quebra (fdm-a1.md)')
    altura = camadas_acima(altura_mm or 1.5 * diametro_mm)
    r = diametro_mm / 2
    m = dict(diametro_mm=diametro_mm, chato_mm=round(CHATO_PINO * r, 3), altura_camadas=altura,
             altura_mm=_mm(altura), furo_diametro_mm=round(diametro_mm + 2 * folga, 2),
             furo_chato_mm=round(CHATO_PINO * r + folga, 3), furo_camadas=altura + 1,
             furo_mm=_mm(altura + 1))
    if espessura_mm is not None:
        total = _camadas_da_peca(espessura_mm)
        _pele(espessura_mm, total, 0, altura + 1, False, True, f'furo do pino de {diametro_mm} mm')
    return m


# Funções do Fusion dos encaixes: cortam (ou somam, no pino) só o `body` dado, com
# x, y em mm no sistema do design. Chame depois da base e do fillet vertical e antes
# de `chanfro_base`: assim o chanfro também pega a borda dos furos abertos na mesa.

def _z_mm(body):
    bb = body.boundingBox
    return round(bb.minPoint.z * 10, 4), round(bb.maxPoint.z * 10, 4)


def _extrudar(body, z0_mm, z1_mm, desenhar, somar=False):
    """Sketch no plano z0, perfis de `desenhar(sk, P)` (None = todos) e extrusão até z1."""
    comp = body.parentComponent
    plano = comp.xYConstructionPlane if abs(z0_mm) < 1e-9 else plano_em(comp, f'{z0_mm} mm')
    sk = comp.sketches.add(plano)

    def P(x, y):
        return sk.modelToSketchSpace(adsk.core.Point3D.create(cm(x), cm(y), cm(z0_mm)))

    perfis = desenhar(sk, P)
    if perfis is None:
        perfis = adsk.core.ObjectCollection.create()
        for i in range(sk.profiles.count):
            perfis.add(sk.profiles.item(i))
    op = adsk.fusion.FeatureOperations
    feats = comp.features.extrudeFeatures
    ei = feats.createInput(perfis, op.JoinFeatureOperation if somar else op.CutFeatureOperation)
    ei.setDistanceExtent(False, adsk.core.ValueInput.createByString(f'{z1_mm - z0_mm} mm'))
    ei.participantBodies = [body]
    return feats.add(ei)


def _circulo(x, y, r):
    def desenhar(sk, P):
        sk.sketchCurves.sketchCircles.addByCenterRadius(P(x, y), cm(r))
    return desenhar


def _fechadura(x, y, r_entrada, largura, curso):
    """Círculo de entrada em (x, y) unido a uma fenda de `largura` que sobe `curso` em +y."""
    def desenhar(sk, P):
        sk.sketchCurves.sketchCircles.addByCenterRadius(P(x, y), cm(r_entrada))
        sk.sketchCurves.sketchCircles.addByCenterRadius(P(x, y + curso), cm(largura / 2))
        sk.sketchCurves.sketchLines.addTwoPointRectangle(P(x - largura / 2, y),
                                                         P(x + largura / 2, y + curso))
    return desenhar


def bolsao_ima(body, x_mm, y_mm, ima='6x3', modo='topo', piso_camadas=PELE_MIN_CAMADAS,
               folga=FOLGA_INSERTO):
    """Bolsão de ímã em (x, y): ver `medidas_ima`. Devolve as medidas + `feature`.

    No modo 'embutido', ponha `mensagem` (a camada exata da pausa) no 1e.
    """
    z0, z1 = _z_mm(body)
    m = medidas_ima(ima, round(z1 - z0, 4), modo, piso_camadas, folga, base_mm=z0)
    m['feature'] = _extrudar(body, *m['z_mm'], _circulo(x_mm, y_mm, m['diametro_mm'] / 2))
    return m


def inserto_porca(body, x_mm, y_mm, rosca='M3', tipo='porca', face=None, passante=True,
                  folga=FOLGA_INSERTO):
    """Porca sextavada ou inserto a quente em (x, y): ver `medidas_porca`.

    O sextavado fica com duas faces paralelas ao eixo x. `passante` (só na porca)
    fura a peça inteira para o parafuso. Devolve as medidas + `features`.
    """
    z0, z1 = _z_mm(body)
    m = medidas_porca(rosca, round(z1 - z0, 4), tipo, face, folga, base_mm=z0)
    r = m['raio_mm']
    if m['forma'] == 'sextavado':
        def desenhar(sk, P):
            cantos = [(-r, 0), (-r / 2, -r * 3 ** 0.5 / 2), (r / 2, -r * 3 ** 0.5 / 2), (r, 0),
                      (r / 2, r * 3 ** 0.5 / 2), (-r / 2, r * 3 ** 0.5 / 2)]
            linhas = sk.sketchCurves.sketchLines
            for (ax, ay), (bx, by) in zip(cantos, cantos[1:] + cantos[:1], strict=True):
                linhas.addByTwoPoints(P(x_mm + ax, y_mm + ay), P(x_mm + bx, y_mm + by))
    else:
        desenhar = _circulo(x_mm, y_mm, r)
    feats = [_extrudar(body, *m['z_mm'], desenhar)]
    if m['passante_mm'] and passante:
        feats.append(_extrudar(body, z0, z1, _circulo(x_mm, y_mm, m['passante_mm'] / 2)))
    m['features'] = feats
    return m


def furo_escareado(body, x_mm, y_mm, parafuso_mm=4.0, cabeca_mm=None, face='topo'):
    """Furo passante com escareado de 90° na `face` ('topo' ou 'fundo'): ver
    `medidas_escareado`. Devolve as medidas + `features`."""
    if face not in ('topo', 'fundo'):
        raise ValueError(f'face {face!r}: use topo ou fundo')
    z0, z1 = _z_mm(body)
    m = medidas_escareado(parafuso_mm, round(z1 - z0, 4), cabeca_mm)
    furo = _extrudar(body, z0, z1, _circulo(x_mm, y_mm, m['furo_mm'] / 2))
    z = z1 if face == 'topo' else z0
    arestas = adsk.core.ObjectCollection.create()
    for ed in body.edges:
        c = adsk.core.Circle3D.cast(ed.geometry)
        if c and abs(c.center.z * 10 - z) < 1e-3 and abs(c.center.x * 10 - x_mm) < 1e-3 \
                and abs(c.center.y * 10 - y_mm) < 1e-3 \
                and abs(c.radius * 10 - m['furo_mm'] / 2) < 1e-3:
            arestas.add(ed)
    if arestas.count != 1:
        raise RuntimeError(f'{body.name}: borda do furo em ({x_mm}, {y_mm}) não encontrada')
    ch = body.parentComponent.features.chamferFeatures
    ci = ch.createInput2()
    ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(
        arestas, adsk.core.ValueInput.createByString(f"{m['escareado_mm']} mm"), False)
    m['features'] = [furo, ch.add(ci)]
    return m


def pendurador(body, x_mm, y_mm, parafuso_mm=4.0, cabeca_mm=8.0, cabeca_alt_mm=2.8,
               curso_mm=None, aba_camadas=10):
    """Buraco de fechadura na face da mesa, entrada em (x, y), curso para +y: ver
    `medidas_pendurador`. Devolve as medidas + `features`."""
    z0, z1 = _z_mm(body)
    m = medidas_pendurador(parafuso_mm, cabeca_mm, cabeca_alt_mm, round(z1 - z0, 4), curso_mm,
                           aba_camadas)
    _, za, zc = (z0 + z for z in m['z_mm'])
    r = m['entrada_mm'] / 2
    m['features'] = [
        _extrudar(body, z0, za, _fechadura(x_mm, y_mm, r, m['fenda_mm'], m['curso_mm'])),
        _extrudar(body, za, zc, _fechadura(x_mm, y_mm, r, m['entrada_mm'], m['curso_mm'])),
    ]
    return m


def pino_alinhamento(body, x_mm, y_mm, diametro_mm=6.0, altura_mm=None, furo=False,
                     face='fundo', chato='+x', folga=FOLGA_JUSTA):
    """Pino em D que sobe do topo de `body` (furo=False) ou o furo que o recebe (furo=True,
    aberto na `face` 'fundo' ou 'topo'). `chato` diz para onde olha a face plana:
    '+x', '-x', '+y' ou '-y'. Pino e furo nas mesmas (x, y) e mesmo `chato`, com a
    peça do furo na posição de uso; impressa virada (furo no 'topo'), espelhe x e o
    `chato` em x. Devolve as medidas + `feature`.
    """
    if chato not in ('+x', '-x', '+y', '-y'):
        raise ValueError(f'chato {chato!r}: use +x, -x, +y ou -y')
    if face not in ('topo', 'fundo'):
        raise ValueError(f'face {face!r}: use topo ou fundo')
    z0, z1 = _z_mm(body)
    m = medidas_pino(diametro_mm, altura_mm, folga, round(z1 - z0, 4) if furo else None)
    if furo:
        r, a = m['furo_diametro_mm'] / 2, m['furo_chato_mm']
        prof = m['furo_mm']
        zs = (z0, z0 + prof) if face == 'fundo' else (z1 - prof, z1)
    else:
        r, a = diametro_mm / 2, m['chato_mm']
        zs = (z1, z1 + m['altura_mm'])
    sinal = -1 if chato[0] == '-' else 1
    meia = (r * r - a * a) ** 0.5 + 0.5    # corda passa do círculo: o Fusion corta o perfil

    def desenhar(sk, P):
        sk.sketchCurves.sketchCircles.addByCenterRadius(P(x_mm, y_mm), cm(r))
        if chato[1] == 'x':
            ini, fim = P(x_mm + sinal * a, y_mm - meia), P(x_mm + sinal * a, y_mm + meia)
        else:
            ini, fim = P(x_mm - meia, y_mm + sinal * a), P(x_mm + meia, y_mm + sinal * a)
        sk.sketchCurves.sketchLines.addByTwoPoints(ini, fim)
        perfis = adsk.core.ObjectCollection.create()
        perfis.add(perfil_por_area(sk, maior=True))
        return perfis

    m['feature'] = _extrudar(body, *zs, desenhar, somar=not furo)
    return m


def texto_em_arco(sk, texto, r_dentro, r_fora, fonte, lado='cima', prop_max=PROP_TEXTO,
                  angulo_max=ARCO_MAX, centro=(0.0, 0.0), espacamento=0.0):
    """Texto seguindo um arco concêntrico, na faixa entre `r_dentro` e `r_fora` (mm).

    Para porta-copo, medalha e plaquinha redonda: `lado = 'cima'` lê da esquerda
    para a direita no alto do círculo, com o pé da letra para dentro; `'baixo'`
    lê da esquerda para a direita no pé do círculo, com o pé da letra para fora.
    Mede o texto reto, dimensiona com `arco_que_cabe()` (respiro de `prop_max`
    na faixa, até `angulo_max` graus), cria o caminho como linha de construção e
    acerta o raio para a letra ficar no meio da faixa. Uma linha só. `fonte` e
    `espacamento` como em `texto_que_cabe()`.

    Devolve dict(texto, altura_mm, angulo_graus, raio_mm, folga_mm, traco_mm,
    aviso): `raio_mm` é o raio do caminho (linha de base), `angulo_graus` o arco
    que o texto ocupa nele e `folga_mm`, a sobra medida entre a letra e a borda de
    fora da faixa.
    """
    if lado not in ('cima', 'baixo'):
        raise ValueError(f"lado {lado!r}: use 'cima' ou 'baixo'")
    if '\n' in texto:
        raise ValueError('texto em arco tem uma linha só')
    P = adsk.core.Point3D.create
    H = adsk.core.HorizontalAlignments.CenterHorizontalAlignment
    cx, cy = centro
    cima = lado == 'cima'

    # 1. texto reto, só para medir largura e altura real
    alt0 = prop_max * (r_fora - r_dentro)
    meia = 2 * alt0 * len(texto)
    ti = sk.sketchTexts.createInput2(texto, cm(alt0))
    ti.setAsMultiLine(P(cm(cx - meia), cm(cy - alt0), 0), P(cm(cx + meia), cm(cy + alt0), 0),
                      H, adsk.core.VerticalAlignments.MiddleVerticalAlignment, 0)
    _fonte_no_input(ti, fonte, espacamento)
    st = sk.sketchTexts.add(ti)
    bb = st.boundingBox
    larg, alto = (bb.maxPoint.x - bb.minPoint.x) * 10, (bb.maxPoint.y - bb.minPoint.y) * 10
    st.deleteMe()
    alt, _ = arco_que_cabe(larg, alto, alt0, r_dentro, r_fora, lado, prop_max, angulo_max)
    larg, alto = larg * alt / alt0, alto * alt / alt0
    # a letra (altura real) no meio da faixa: borda de fora da letra neste raio
    alvo = r_fora - (r_fora - r_dentro - alto) / 2

    def criar(raio):
        meio = 90.0 if cima else 270.0
        a0 = math.radians(meio - angulo_max / 2)
        arco = sk.sketchCurves.sketchArcs.addByCenterStartSweep(
            P(cm(cx), cm(cy), 0),
            P(cm(cx + raio * math.cos(a0)), cm(cy + raio * math.sin(a0)), 0),
            math.radians(angulo_max))
        arco.isConstruction = True
        ti = sk.sketchTexts.createInput2(texto, cm(alt))
        ti.setAsAlongPath(arco, True, H, 0)   # o Fusion vira a letra para ler nos dois lados
        _fonte_no_input(ti, fonte, espacamento)
        st = sk.sketchTexts.add(ti)
        bb = st.boundingBox
        # ponto mais longe do centro, no meio do arco: topo da letra (cima), pé (baixo)
        fora = (bb.maxPoint.y * 10 - cy) if cima else (cy - bb.minPoint.y * 10)
        return st, arco, fora

    raio = alvo - (alto if cima else 0.0)
    st, arco, fora = criar(raio)
    if abs(alvo - fora) > 0.05:
        st.deleteMe()
        arco.deleteMe()
        raio += alvo - fora
        st, arco, fora = criar(raio)
    folga = r_fora - fora
    if folga < -1e-2:
        raise RuntimeError(f'texto em arco passou {-folga:.2f} mm da faixa')
    # ângulo na linha de base de verdade (o de arco_que_cabe é estimado)
    return dict(texto=st, altura_mm=alt, angulo_graus=round(math.degrees(larg / raio), 1),
                raio_mm=round(raio, 2),
                folga_mm=round(max(folga, 0.0), 2),
                traco_mm=round(traco_estimado(fonte, alt), 2), aviso=aviso_traco(fonte, alt))


# --- texturas de superfície (F5) --------------------------------------------
# A peça deixa de ser chapa lisa: nervuras ou canais ao redor (vaso), facetado por fora,
# grade de furos hexagonais (fundo leve) e recartilhado (tampa, botão). Padrão com muita
# instância deixa o Fusion lento e a malha pesada: todo padrão passa por
# `checar_instancias` e usa `patternComputeOption` ('identico' por padrão: cada cópia é
# igual à primeira, sem recalcular a interseção). Corte que entra na parede passa por
# `parede_que_sobra`: nunca menos que PAREDE_AVISO_MM.

INSTANCIAS_MAX = 96        # cópias por padrão; acima disso o Fusion arrasta
COMPUTE_PADRAO = ('identico', 'ajustar', 'otimizado')
TEXTURAS_VASO = ('lisa', 'nervuras', 'canais', 'facetado')
LADOS_FACETADO = (5, 36)
FURO_HEX = 6.0             # mm entre faces do hexágono
BARRA_HEX = 2.0            # mm de plástico entre dois furos
MARGEM_HEX = 2.0           # mm de fundo inteiro junto da parede e da divisória
RECUO_FACETA = 0.1         # faceta entra 0,1 mm na parede: sem contato tangente no Fusion


def checar_instancias(n, maximo=INSTANCIAS_MAX):
    """Número de cópias de um padrão: inteiro de 1 a `maximo`, senão ValueError."""
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError(f'{n!r} instâncias: use um inteiro a partir de 1')
    if n > maximo:
        raise ValueError(f'{n} instâncias passam do limite de {maximo}: o Fusion fica lento e '
                         'a malha pesada; use menos cópias ou elementos maiores')
    return n


def parede_que_sobra(parede_mm, profundidade_mm, oque='corte'):
    """Parede que fica atrás de um corte de `profundidade_mm`; abaixo de 0,8 mm, ValueError.

    O slicer ignora parede mais fina que PAREDE_AVISO_MM (some sem aviso, fdm-a1.md).
    """
    if profundidade_mm < 0:
        raise ValueError(f'{oque}: profundidade {profundidade_mm} mm negativa')
    sobra = parede_mm - profundidade_mm
    if sobra < PAREDE_AVISO_MM - 1e-9:
        raise ValueError(f'{oque} de {profundidade_mm} mm deixa {sobra:.2f} mm de parede, '
                         f'abaixo de {PAREDE_AVISO_MM} mm: o slicer apaga; corte mais raso ou '
                         'parede mais grossa')
    return round(sobra, 4)


def _checar_compute(compute):
    if compute not in COMPUTE_PADRAO:
        raise ValueError(f'compute {compute!r}: use um de {COMPUTE_PADRAO}')


def medidas_nervuras(n, largura_mm, profundidade_mm, raio_min_mm, parede_mm, modo='relevo',
                     maximo=INSTANCIAS_MAX):
    """Confere `n` nervuras (relevo, para fora) ou canais (corte, para dentro) ao redor.

    `raio_min_mm` é o raio de fora mais estreito do trecho: é lá que elas ficam mais
    juntas. Nervura ou vão mais fino que 0,8 mm some no slicer; canal não deixa a parede
    abaixo de 0,8 mm. Devolve dict(n, passo_mm, vao_mm, largura_mm, profundidade_mm,
    parede_min_mm, sobreposicao_mm, modo): `sobreposicao_mm` é quanto a nervura entra na
    parede para colar nela (menos que a parede: não chega ao lado de dentro).
    """
    if modo not in ('relevo', 'canal'):
        raise ValueError(f"modo {modo!r}: use 'relevo' ou 'canal'")
    checar_instancias(n, maximo)
    oque = 'nervura' if modo == 'relevo' else 'canal'
    if largura_mm < PAREDE_AVISO_MM:
        raise ValueError(f'{oque} de {largura_mm} mm de largura: abaixo de {PAREDE_AVISO_MM} mm '
                         'o slicer apaga')
    if profundidade_mm <= 0:
        raise ValueError(f'{oque}: profundidade precisa passar de 0')
    passo = 2 * math.pi * raio_min_mm / n
    vao = passo - largura_mm
    if vao < PAREDE_AVISO_MM - 1e-9:
        raise ValueError(f'{n} {oque}s de {largura_mm} mm em raio {raio_min_mm} mm deixam '
                         f'{vao:.2f} mm entre elas: use menos ou mais finas')
    if modo == 'relevo':
        parede_min = round(parede_mm, 4)
    else:
        parede_min = parede_que_sobra(parede_mm, profundidade_mm, 'canal')
    return dict(n=n, passo_mm=round(passo, 2), vao_mm=round(vao, 2), largura_mm=largura_mm,
                profundidade_mm=profundidade_mm, parede_min_mm=parede_min,
                sobreposicao_mm=round(min(0.5, parede_mm / 2), 3), modo=modo)


def perfil_nervura(r0, z0, r1, z1, profundidade_mm, modo='relevo', sobreposicao_mm=0.5,
                   folga_mm=1.0):
    """Polígono (raio, z) em mm da seção de uma nervura ao longo da parede de fora.

    A parede de fora é a reta de (r0, z0) a (r1, z1). Em 'relevo' a nervura sai
    `profundidade_mm` para fora, entra `sobreposicao_mm` na parede e começa numa rampa a
    45° (sem balanço embaixo); o topo é plano, virado para cima. Em 'canal' o corte entra
    `profundidade_mm`, passa `folga_mm` para fora da parede e o teto, que fica em cima e
    virado para baixo, é a rampa a 45°.
    """
    if z1 <= z0:
        raise ValueError('trecho da nervura precisa subir: z1 > z0')
    s = (r1 - r0) / (z1 - z0)
    if abs(s) >= 1:
        raise ValueError('parede a 45° ou mais da vertical: nervura sem apoio')
    p = profundidade_mm

    def r(z):
        return r0 + s * (z - z0)

    rampa = p / (1 - s)      # sobe `rampa` enquanto sai s * rampa + p: nunca mais que 45°
    if rampa >= z1 - z0:
        raise ValueError(f'trecho de {z1 - z0:.1f} mm curto para a rampa de {rampa:.1f} mm')
    if modo == 'relevo':
        zb = z0 + rampa
        return [(r(z0) - sobreposicao_mm, z0), (r(z0), z0), (r(zb) + p, zb),
                (r(z1) + p, z1), (r(z1) - sobreposicao_mm, z1)]
    if modo == 'canal':
        zt = z1 - rampa
        return [(r(z0) - p, z0), (r(z0) + folga_mm, z0), (r(z1) + folga_mm, z1),
                (r(z1), z1), (r(zt) - p, zt)]
    raise ValueError(f"modo {modo!r}: use 'relevo' ou 'canal'")


def secoes_facetado(r0, z0, r1, z1, lados, parede_mm, recuo_mm=RECUO_FACETA, folga_mm=0.5):
    """Seções do facetado por fora num trecho cônico de parede, (r0, z0) a (r1, z1).

    O polígono de `lados` tem a face tangente à parede (menos `recuo_mm`) e a quina para
    fora: só soma plástico, e a parede mínima fica `parede_mm - recuo_mm`. A capa nasce
    dentro da parede numa saia com a QUINA a 45° (sem balanço) e fecha em cima num
    telhado igual. Devolve dict(secoes=[(z, apótema)] × 4, nucleo=[(z, raio)] × 2,
    sobra_canto_mm, parede_min_mm, canto_graus, lados): as seções vão de baixo para
    cima (saia, corpo, telhado) e o núcleo é o cone, no meio da parede, que sai da capa
    para ela não encher o lado de dentro.
    """
    lo, hi = LADOS_FACETADO
    if isinstance(lados, bool) or not isinstance(lados, int) or not lo <= lados <= hi:
        raise ValueError(f'{lados!r} lados: use de {lo} a {hi}')
    if z1 <= z0:
        raise ValueError('trecho do facetado precisa subir: z1 > z0')
    c = math.cos(math.pi / lados)
    s = (r1 - r0) / (z1 - z0)
    canto = math.degrees(math.atan(abs(s) / c))
    if canto > 45 + 1e-6:
        raise ValueError(f'quina do facetado a {canto:.0f}° da vertical pede suporte: '
                         'parede mais em pé ou mais lados')
    parede_min = parede_que_sobra(parede_mm, recuo_mm, 'faceta')

    def r(z):
        return r0 + s * (z - z0)

    def apot(z):
        return r(z) - recuo_mm

    def sobra(z):            # quanto a quina passa da parede
        return apot(z) / c - r(z)

    # saia: a quina cresce 1 mm por mm (45°) até alcançar o corpo em zj
    zj = z0 + folga_mm
    for _ in range(8):
        zj = z0 + sobra(zj) / (1 - s) + folga_mm
    # telhado: a quina recolhe 1 mm por mm a partir de zk até z1
    zk = z1 - folga_mm
    for _ in range(8):
        zk = z1 - sobra(zk) / (1 + s) - folga_mm
    if zk - zj < 1:
        raise ValueError(f'trecho de {z1 - z0:.1f} mm curto para o facetado: '
                         'vaso mais alto ou mais lados')
    secoes = [(z0, apot(zj) - (zj - z0) * c), (zj, apot(zj)), (zk, apot(zk)),
              (z1, apot(zk) - (z1 - zk) * c)]
    meio = parede_mm / 2
    nucleo = [(z0 - 1, r(z0 - 1) - meio), (z1 + 1, r(z1 + 1) - meio)]
    return dict(secoes=[(round(z, 4), round(a, 4)) for z, a in secoes],
                nucleo=[(round(z, 4), round(rr, 4)) for z, rr in nucleo],
                sobra_canto_mm=round(max(sobra(zj), sobra(zk)), 2), parede_min_mm=parede_min,
                canto_graus=round(canto, 1), lados=lados)


def medidas_grade_hex(area_x_mm, area_y_mm, furo_mm=FURO_HEX, barra_mm=BARRA_HEX,
                      margem_mm=MARGEM_HEX, maximo=INSTANCIAS_MAX):
    """Grade de furos hexagonais (face em cima e embaixo) num retângulo de fundo.

    Dois furos semente, A e B (B meia passada à frente nos dois eixos, colmeia), viram
    `nx` × `ny` cópias num padrão retangular de passo (`passo_x_mm`, `passo_y_mm`).
    `origem_mm` é o centro de A em relação ao centro da área: a grade fica centrada,
    com pelo menos `margem_mm` de fundo inteiro em volta. Barra ou margem abaixo de
    0,8 mm some no slicer. Devolve também `furos` (2 × nx × ny), `instancias` (nx × ny,
    o que o padrão copia) e `aberto_pct`.
    """
    if furo_mm < 2 * PAREDE_AVISO_MM:
        raise ValueError(f'furo de {furo_mm} mm pequeno demais: fecha na impressão')
    for nome, v in (('barra', barra_mm), ('margem', margem_mm)):
        if v < PAREDE_AVISO_MM - 1e-9:
            raise ValueError(f'{nome} de {v} mm: abaixo de {PAREDE_AVISO_MM} mm o slicer apaga')
    d = furo_mm + barra_mm               # centro a centro, de face a face
    px, py = d * math.sqrt(3), d
    largura = 2 * furo_mm / math.sqrt(3)  # de quina a quina
    livre_x, livre_y = area_x_mm - 2 * margem_mm, area_y_mm - 2 * margem_mm
    nx = math.floor((livre_x - largura - px / 2) / px + 1e-9) + 1
    ny = math.floor((livre_y - furo_mm - py / 2) / py + 1e-9) + 1
    if nx < 1 or ny < 1:
        raise ValueError(f'área de {area_x_mm} × {area_y_mm} mm pequena para furos de '
                         f'{furo_mm} mm com margem de {margem_mm} mm')
    checar_instancias(nx * ny, maximo)
    bloco_x = (nx - 1) * px + px / 2 + largura
    bloco_y = (ny - 1) * py + py / 2 + furo_mm
    area_furo = math.sqrt(3) / 2 * furo_mm ** 2
    return dict(furo_mm=furo_mm, barra_mm=barra_mm, margem_mm=margem_mm,
                passo_x_mm=round(px, 4), passo_y_mm=round(py, 4), nx=nx, ny=ny,
                origem_mm=(round(-bloco_x / 2 + largura / 2, 4),
                           round(-bloco_y / 2 + furo_mm / 2, 4)),
                instancias=nx * ny, furos=2 * nx * ny,
                aberto_pct=round(100 * 2 * nx * ny * area_furo / (area_x_mm * area_y_mm), 1))


def medidas_recartilhado(raio_mm, n, profundidade_mm=0.6, angulo_graus=90.0, parede_mm=None,
                         maximo=INSTANCIAS_MAX):
    """Confere `n` cortes em V ao redor de um cilindro de `raio_mm` (tampa, botão).

    `angulo_graus` é a abertura do V. A boca do V (`abertura_mm`) precisa de 0,8 mm, senão
    o bico fecha o corte, e cabe no passo (cortes vizinhos não se comem). Com `parede_mm`
    (peça oca), o fundo do V não deixa menos de 0,8 mm. Devolve dict(n, passo_mm,
    abertura_mm, profundidade_mm, angulo_graus, parede_min_mm).
    """
    checar_instancias(n, maximo)
    if not 30 <= angulo_graus <= 120:
        raise ValueError(f'V de {angulo_graus}°: use de 30 a 120')
    if profundidade_mm <= 0 or profundidade_mm >= raio_mm:
        raise ValueError(f'profundidade {profundidade_mm} mm fora do cilindro de raio {raio_mm}')
    abertura = 2 * profundidade_mm * math.tan(math.radians(angulo_graus / 2))
    passo = 2 * math.pi * raio_mm / n
    if abertura < PAREDE_AVISO_MM - 1e-9:
        raise ValueError(f'V de {abertura:.2f} mm de boca: abaixo de {PAREDE_AVISO_MM} mm o bico '
                         'fecha o corte; corte mais fundo ou mais aberto')
    if abertura > passo + 1e-9:
        raise ValueError(f'{n} cortes de {abertura:.2f} mm não cabem no passo de {passo:.2f} mm: '
                         'use menos cortes')
    parede_min = None if parede_mm is None else \
        parede_que_sobra(parede_mm, profundidade_mm, 'recartilhado')
    return dict(n=n, passo_mm=round(passo, 2), abertura_mm=round(abertura, 2),
                profundidade_mm=profundidade_mm, angulo_graus=angulo_graus,
                parede_min_mm=parede_min)


# Funções do Fusion das texturas: mexem só no `body` dado. Ordem: depois da base, do
# shell, de `chanfro_base` e de `acabamento_topo`, e antes do relevo de cor. Com a
# textura antes, o chanfro e o fillet percorrem centenas de arestas a mais: na grade de
# 180 furos do organizador, 34 s em vez de 5.

def _compute(nome):
    _checar_compute(nome)
    o = adsk.fusion.PatternComputeOptions
    return {'identico': o.IdenticalPatternCompute, 'ajustar': o.AdjustPatternCompute,
            'otimizado': o.OptimizedPatternCompute}[nome]


def _eixo_z(comp, centro):
    """Eixo vertical por `centro` (mm): o eixo Z da origem, ou uma linha 3D num sketch."""
    if abs(centro[0]) < 1e-9 and abs(centro[1]) < 1e-9:
        return comp.zConstructionAxis
    sk = comp.sketches.add(comp.xYConstructionPlane)
    sk.isVisible = False
    P = adsk.core.Point3D.create
    linha = sk.sketchCurves.sketchLines.addByTwoPoints(
        P(cm(centro[0]), cm(centro[1]), 0), P(cm(centro[0]), cm(centro[1]), 1))
    linha.isConstruction = True
    return linha


def _padrao_circular(comp, feature, n, eixo, compute):
    feats = comp.features.circularPatternFeatures
    ents = adsk.core.ObjectCollection.create()
    ents.add(feature)
    ci = feats.createInput(ents, eixo)
    ci.quantity = adsk.core.ValueInput.createByReal(n)
    ci.totalAngle = adsk.core.ValueInput.createByString('360 deg')
    ci.isSymmetric = False
    ci.patternComputeOption = _compute(compute)
    return feats.add(ci)


def _poligono(sk, P, pontos):
    linhas = sk.sketchCurves.sketchLines
    for a, b in zip(pontos, pontos[1:] + pontos[:1], strict=False):
        linhas.addByTwoPoints(P(*a), P(*b))


def nervuras(body, pontos_rz, n, largura_mm, modo='relevo', compute='identico'):
    """Nervuras (relevo, somadas) ou canais (corte) de `largura_mm` ao redor do eixo Z.

    `pontos_rz` é a seção de `perfil_nervura` (raio, z em mm); a primeira é extrudada
    simétrica no plano XZ e o padrão circular faz as outras `n - 1`. Confira antes com
    `medidas_nervuras` (parede e vão). Devolve dict(feature, padrao, n).
    """
    checar_instancias(n)
    if modo not in ('relevo', 'canal'):
        raise ValueError(f"modo {modo!r}: use 'relevo' ou 'canal'")
    comp = body.parentComponent
    sk = comp.sketches.add(comp.xZConstructionPlane)

    def P(r, z):   # pelo modelo: no plano XZ o y do sketch é o -z do mundo
        return sk.modelToSketchSpace(adsk.core.Point3D.create(cm(r), 0, cm(z)))

    _poligono(sk, P, list(pontos_rz))
    op = adsk.fusion.FeatureOperations
    feats = comp.features.extrudeFeatures
    ei = feats.createInput(sk.profiles.item(0), op.JoinFeatureOperation if modo == 'relevo'
                           else op.CutFeatureOperation)
    ei.setSymmetricExtent(adsk.core.ValueInput.createByString(f'{largura_mm} mm'), True)
    ei.participantBodies = [body]
    feat = feats.add(ei)
    padrao = _padrao_circular(comp, feat, n, comp.zConstructionAxis, compute) if n > 1 else None
    return dict(feature=feat, padrao=padrao, n=n)


def facetado(body, secoes, lados, nucleo):
    """Capa poligonal de `lados` somada por fora de `body` (vaso facetado/low-poly).

    `secoes` e `nucleo` vêm de `secoes_facetado` ou de `secoes_torcidas` (F6). Seção é
    (z, apótema) ou (z, apótema, giro em graus): o polígono gira junto (torção). A saia
    (duas primeiras seções) e o telhado (duas últimas) são lofts próprios, com a quina a
    45°; o corpo é um loft só por todas as seções do meio (liso, mesmo torcido). O núcleo
    sai da capa e a capa entra em `body` com `combineFeatures`. Devolve dict(capa, lados).
    """
    comp = body.parentComponent
    feats = comp.features
    op = adsk.fusion.FeatureOperations
    c = math.cos(math.pi / lados)

    def esboco(z):
        plano = comp.xYConstructionPlane if abs(z) < 1e-9 else plano_em(comp, f'{z} mm')
        sk = comp.sketches.add(plano)
        sk.isVisible = False      # o loft não esconde a seção, e ela suja a conferência
        if plano is not comp.xYConstructionPlane:
            plano.isLightBulbOn = False

        def P(x, y):
            return sk.modelToSketchSpace(adsk.core.Point3D.create(cm(x), cm(y), cm(z)))
        return sk, P

    def loft(perfis, operacao=op.NewBodyFeatureOperation):
        li = feats.loftFeatures.createInput(operacao)
        for p in perfis:
            li.loftSections.add(p)
        li.isSolid = True
        return feats.loftFeatures.add(li).bodies.item(0)

    def combinar(alvo, ferramentas, operacao):
        tools = adsk.core.ObjectCollection.create()
        for f in ferramentas:
            tools.add(f)
        ci = feats.combineFeatures.createInput(alvo, tools)
        ci.operation = operacao
        ci.isKeepToolBodies = False
        return feats.combineFeatures.add(ci)

    perfis = []
    for secao in secoes:
        z, apotema = secao[0], secao[1]
        giro = math.radians(secao[2]) if len(secao) > 2 else 0.0
        sk, P = esboco(z)
        raio = apotema / c
        _poligono(sk, P, [(raio * math.cos((2 * k + 1) * math.pi / lados + giro),
                           raio * math.sin((2 * k + 1) * math.pi / lados + giro))
                          for k in range(lados)])
        perfis.append(sk.profiles.item(0))
    if len(perfis) >= 4:      # saia, corpo (um loft por todas as do meio), telhado
        grupos = [perfis[:2], perfis[1:-1], perfis[-2:]]
    else:
        grupos = [list(par) for par in zip(perfis, perfis[1:], strict=False)]
    pedacos = [loft(g) for g in grupos]
    capa = pedacos[0]
    if len(pedacos) > 1:
        combinar(capa, pedacos[1:], op.JoinFeatureOperation)
    circulos = []
    for z, raio in nucleo:
        sk, P = esboco(z)
        sk.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0), cm(raio))
        circulos.append(sk.profiles.item(0))
    combinar(capa, [loft(circulos)], op.CutFeatureOperation)
    combinar(body, [capa], op.JoinFeatureOperation)
    return dict(capa=capa, lados=lados)


def grade_hex(body, centros_mm, area_mm, espessura_mm, furo_mm=FURO_HEX, barra_mm=BARRA_HEX,
              margem_mm=MARGEM_HEX, compute='identico'):
    """Fundo vazado: furos hexagonais em colmeia, do z de baixo de `body` até `espessura_mm`.

    Uma área `area_mm` (x, y) centrada em cada ponto de `centros_mm` (um por
    compartimento, todos do mesmo tamanho): o mesmo par de sementes em cada área e um só
    padrão retangular copia todas. Chame depois de `chanfro_base` e `acabamento_topo`: a
    borda dos furos na mesa fica sem chanfro e a validação 1c avisa (aviso esperado; o
    pé de elefante só estreita a primeira camada do furo). Devolve as medidas de
    `medidas_grade_hex` + `feature`, `padrao` e `furos` (total na peça).
    """
    m = medidas_grade_hex(area_mm[0], area_mm[1], furo_mm, barra_mm, margem_mm)
    raio = furo_mm / math.sqrt(3)
    px, py = m['passo_x_mm'], m['passo_y_mm']
    ox, oy = m['origem_mm']

    def desenhar(sk, P):
        for cx, cy in centros_mm:
            for x, y in ((cx + ox, cy + oy), (cx + ox + px / 2, cy + oy + py / 2)):
                _poligono(sk, P, [(x + raio * math.cos(k * math.pi / 3),
                                   y + raio * math.sin(k * math.pi / 3)) for k in range(6)])

    z0, _ = _z_mm(body)
    feat = _extrudar(body, z0, z0 + espessura_mm, desenhar)
    comp = body.parentComponent
    padrao = None
    if m['instancias'] > 1:
        feats = comp.features.rectangularPatternFeatures
        ents = adsk.core.ObjectCollection.create()
        ents.add(feat)
        VI = adsk.core.ValueInput
        ri = feats.createInput(ents, comp.xConstructionAxis, VI.createByReal(m['nx']),
                               VI.createByString(f'{px} mm'),
                               adsk.fusion.PatternDistanceType.SpacingPatternDistanceType)
        ri.setDirectionTwo(comp.yConstructionAxis, VI.createByReal(m['ny']),
                           VI.createByString(f'{py} mm'))
        ri.patternComputeOption = _compute(compute)
        padrao = feats.add(ri)
    m.update(feature=feat, padrao=padrao, furos=m['furos'] * len(centros_mm))
    return m


def recartilhado(body, n, profundidade_mm=0.6, angulo_graus=90.0, centro=(0.0, 0.0),
                 raio_mm=None, parede_mm=None, compute='identico'):
    """`n` cortes em V verticais ao redor de um cilindro (tampa de rosca, botão).

    O V atravessa toda a altura de `body`. `raio_mm` padrão: meia largura da caixa em x.
    Confere com `medidas_recartilhado` (boca do V, passo, parede). Depois do
    `chanfro_base`: a validação 1c avisa as arestas do V na mesa (aviso esperado).
    Devolve as medidas + `feature` e `padrao`.
    """
    z0, z1 = _z_mm(body)
    if raio_mm is None:
        bb = body.boundingBox
        raio_mm = round((bb.maxPoint.x - bb.minPoint.x) * 10 / 2, 4)
    m = medidas_recartilhado(raio_mm, n, profundidade_mm, angulo_graus, parede_mm)
    cx, cy = centro
    fora = 1.0
    meia = (profundidade_mm + fora) * math.tan(math.radians(angulo_graus / 2))

    def desenhar(sk, P):
        _poligono(sk, P, [(cx + raio_mm - profundidade_mm, cy),
                          (cx + raio_mm + fora, cy - meia), (cx + raio_mm + fora, cy + meia)])

    feat = _extrudar(body, z0, z1, desenhar)
    comp = body.parentComponent
    m.update(feature=feat, padrao=_padrao_circular(comp, feat, n, _eixo_z(comp, centro), compute))
    return m


# --- vaso em spline e torção (F6) -------------------------------------------
# Perfil do vaso por pontos de controle (`sketchFittedSplines`) e capa poligonal torcida
# (lofts entre polígonos girados aos poucos). O balanço é conferido ponto a ponto: o
# perfil vem amostrado (raio, z) e todo trecho entre duas amostras passa por
# `checar_balanco_curva`, não só a reta do pé à boca. A spline natural daqui é a
# conferência antes do Fusion; no Fusion, a curva de verdade é amostrada com
# `amostrar_curva` e conferida de novo (a spline do Fusion não é idêntica à natural).

PERFIS_VASO = ('reto', 'spline')
BALANCO_MAX_GRAUS = 45.0    # da vertical: acima disso a parede pede suporte (fdm-a1.md)
PASSO_TORCAO = 3.0          # graus de giro entre duas seções vizinhas da capa torcida
PASSO_Z_CURVA = 4.0         # mm entre seções quando o perfil é curvo
SECOES_MAX = 40             # seções da capa; acima disso o loft arrasta o Fusion
NUCLEO_MAX = 12             # círculos do núcleo (só precisa ficar no meio da parede)


def alturas_dos_raios(n, z0, z1):
    """Alturas iguais, de `z0` a `z1`, para `n` raios de controle (pé ... gargalo)."""
    if isinstance(n, bool) or not isinstance(n, int) or n < 3:
        raise ValueError(f'{n!r} raios: a spline pede ao menos 3 (pé, barriga, boca)')
    if z1 <= z0:
        raise ValueError('a spline precisa subir: z1 > z0')
    return [z0 + (z1 - z0) * i / (n - 1) for i in range(n)]


def spline_natural(raios, alturas, por_trecho=24):
    """Amostras (raio, z) da spline cúbica natural r(z) pelos pontos de controle.

    `alturas` crescentes, `raios` positivos. Devolve `por_trecho` amostras por trecho
    entre dois pontos de controle, da primeira altura à última. É a conferência pura do
    perfil: o Fusion passa a própria spline pelos mesmos pontos (parecida, não igual).
    """
    n = len(raios)
    if n != len(alturas) or n < 3:
        raise ValueError('raios e alturas: mesma quantidade, ao menos 3')
    if any(r <= 0 for r in raios):
        raise ValueError(f'raios {list(raios)}: todos precisam ser positivos')
    h = [b - a for a, b in zip(alturas, alturas[1:], strict=False)]
    if any(x <= 0 for x in h):
        raise ValueError('alturas da spline precisam crescer sempre')
    # segundas derivadas M, com M nas pontas = 0 (natural): sistema tridiagonal (Thomas)
    m = [0.0] * n
    if n > 2:
        sub, diag, sup, d = [], [], [], []
        for i in range(1, n - 1):
            sub.append(h[i - 1])
            diag.append(2 * (h[i - 1] + h[i]))
            sup.append(h[i])
            d.append(6 * ((raios[i + 1] - raios[i]) / h[i] - (raios[i] - raios[i - 1]) / h[i - 1]))
        for i in range(1, len(diag)):
            f = sub[i] / diag[i - 1]
            diag[i] -= f * sup[i - 1]
            d[i] -= f * d[i - 1]
        x = [0.0] * len(diag)
        x[-1] = d[-1] / diag[-1]
        for i in range(len(diag) - 2, -1, -1):
            x[i] = (d[i] - sup[i] * x[i + 1]) / diag[i]
        m[1:-1] = x
    pts = []
    for i in range(n - 1):
        za, zb, hi = alturas[i], alturas[i + 1], h[i]
        for k in range(por_trecho + (i == n - 2)):
            z = za + hi * k / por_trecho
            r = (m[i] * (zb - z) ** 3 / (6 * hi) + m[i + 1] * (z - za) ** 3 / (6 * hi)
                 + (raios[i] / hi - m[i] * hi / 6) * (zb - z)
                 + (raios[i + 1] / hi - m[i + 1] * hi / 6) * (z - za))
            pts.append((r, z))
    return pts


def balanco_da_curva(pontos_rz):
    """Maior inclinação (graus da vertical) entre amostras vizinhas e o z onde ocorre.

    Curva que desce (z volta para trás) dá mais de 90°: dobra, balanço puro.
    """
    if len(pontos_rz) < 2:
        raise ValueError('curva com menos de 2 pontos')
    pior, z_pior = 0.0, pontos_rz[0][1]
    for (ra, za), (rb, zb) in zip(pontos_rz, pontos_rz[1:], strict=False):
        if abs(rb - ra) < 1e-12 and abs(zb - za) < 1e-12:
            continue
        ang = math.degrees(math.atan2(abs(rb - ra), zb - za))
        if ang > pior:
            pior, z_pior = ang, (za + zb) / 2
    return round(pior, 2), round(z_pior, 2)


def checar_balanco_curva(pontos_rz, oque='perfil', limite=BALANCO_MAX_GRAUS):
    """Inclinação máxima da curva em graus; acima de `limite` em qualquer trecho, ValueError."""
    ang, z = balanco_da_curva(pontos_rz)
    if ang > limite + 1e-6:
        raise ValueError(f'{oque} a {ang:.0f}° da vertical perto de z {z:.1f} mm pede suporte: '
                         'aproxime os raios vizinhos ou aumente a altura')
    return ang


def raio_em(pontos_rz, z):
    """Raio da curva amostrada na altura `z` (interpolação linear; fora, prolonga a ponta)."""
    if len(pontos_rz) < 2:
        raise ValueError('curva com menos de 2 pontos')
    if z <= pontos_rz[0][1]:
        (ra, za), (rb, zb) = pontos_rz[0], pontos_rz[1]
    elif z >= pontos_rz[-1][1]:
        (ra, za), (rb, zb) = pontos_rz[-2], pontos_rz[-1]
    else:
        lo, hi = 0, len(pontos_rz) - 1
        while hi - lo > 1:
            meio = (lo + hi) // 2
            if pontos_rz[meio][1] <= z:
                lo = meio
            else:
                hi = meio
        (ra, za), (rb, zb) = pontos_rz[lo], pontos_rz[hi]
    if zb - za < 1e-12:
        return ra
    return ra + (rb - ra) * (z - za) / (zb - za)


def secoes_torcidas(perfil_rz, lados, parede_mm, torcao_graus=0.0, recuo_mm=RECUO_FACETA,
                    folga_mm=0.5, passo_graus=PASSO_TORCAO, passo_z_mm=PASSO_Z_CURVA,
                    secoes_max=SECOES_MAX):
    """Seções da capa facetada que segue um perfil qualquer e gira `torcao_graus`.

    Generaliza `secoes_facetado` (F5) para perfil curvo (spline) e torção. `perfil_rz` é
    a parede externa amostrada (raio, z), z crescente, do começo ao fim da capa. A face
    do polígono fica tangente à parede (menos `recuo_mm`), a saia e o telhado não giram e
    têm a quina a 45°, e o corpo gira por igual de baixo para cima, com seções a cada
    `passo_graus` de giro e a cada `passo_z_mm` de perfil curvo (no máximo `secoes_max`).

    Balanço, conta conservadora por seção: a quina do polígono abre |dr/dz| / cos(180°/
    lados) por mm (como no F5) e a torção empurra a face ω · apótema · tan(180°/lados)
    (ω = giro por mm). A soma passa de tan 45°, ValueError. Devolve dict(secoes=[(z,
    apótema, giro°)], nucleo=[(z, raio)], balanco_graus, passo_graus, n_secoes,
    sobra_canto_mm, parede_min_mm, lados, torcao_graus).
    """
    lo, hi = LADOS_FACETADO
    if isinstance(lados, bool) or not isinstance(lados, int) or not lo <= lados <= hi:
        raise ValueError(f'{lados!r} lados: use de {lo} a {hi}')
    pts = [(float(r), float(z)) for r, z in perfil_rz]
    if len(pts) < 2:
        raise ValueError('perfil com menos de 2 pontos')
    checar_balanco_curva(pts, 'parede do vaso')
    z0, z1 = pts[0][1], pts[-1][1]
    if z1 <= z0:
        raise ValueError('trecho do facetado precisa subir: z final > z inicial')
    parede_min = parede_que_sobra(parede_mm, recuo_mm, 'faceta')
    c, tg = math.cos(math.pi / lados), math.tan(math.pi / lados)

    def r(z):
        return raio_em(pts, z)

    def s(z, d=0.25):
        za, zb = max(z0, z - d), min(z1, z + d)
        return (r(zb) - r(za)) / (zb - za)

    def apot(z):
        return r(z) - recuo_mm

    # saia: quina cresce 1 mm por mm (45°) de dentro da parede em z0 até o corpo em zj
    canto0 = r(z0) - folga_mm * (1 - s(z0))
    zj = z0 + folga_mm
    for _ in range(40):
        zj = z0 + apot(zj) / c - canto0
    # telhado: a quina recolhe 1 mm por mm de zk até dentro da parede em z1
    canto1 = r(z1) - folga_mm * (1 + s(z1))
    zk = z1 - folga_mm
    for _ in range(40):
        zk = z1 - (apot(zk) / c - canto1)
    if zk - zj < 1:
        raise ValueError(f'trecho de {z1 - z0:.1f} mm curto para o facetado: '
                         'vaso mais alto ou mais lados')
    # perfil curvo entre zj e zk? (desvio da corda acima de 0,05 mm)
    curvo = any(abs(rr - (r(zj) + (r(zk) - r(zj)) * (z - zj) / (zk - zj))) > 0.05
                for rr, z in pts if zj < z < zk)
    trechos = max(1, math.ceil(abs(torcao_graus) / passo_graus - 1e-9),
                  math.ceil((zk - zj) / passo_z_mm) if curvo else 1)
    trechos = min(trechos, secoes_max - 3)
    zs = [zj + (zk - zj) * i / trechos for i in range(trechos + 1)]
    omega = math.radians(torcao_graus) / (zk - zj)

    def giro(z):
        return torcao_graus * (z - zj) / (zk - zj)

    # balanço: em cada seção e em cada amostra do perfil dentro do corpo
    pior, z_pior = 0.0, zj
    for z in sorted(set(zs + [z for _, z in pts if zj < z < zk])):
        ang = math.degrees(math.atan(abs(s(z)) / c + abs(omega) * apot(z) * tg))
        if ang > pior:
            pior, z_pior = ang, z
    if pior > BALANCO_MAX_GRAUS + 1e-6:
        raise ValueError(f'facetado torcido a {pior:.0f}° da vertical perto de z {z_pior:.1f} '
                         'mm pede suporte: menos torção, mais lados ou perfil mais em pé')
    secoes = ([(z0, apot(zj) - (zj - z0) * c, 0.0)]
              + [(z, apot(z), giro(z)) for z in zs]
              + [(z1, apot(zk) - (z1 - zk) * c, torcao_graus)])
    # núcleo no meio da parede, de 1 mm abaixo a 1 mm acima da capa
    meio = parede_mm / 2
    if curvo:
        passo = max(1, math.ceil(len(zs) / (NUCLEO_MAX - 2)))
        alturas = [z0 - 1] + zs[::passo] + ([zk] if zs[::passo][-1] != zk else []) + [z1 + 1]
    else:
        alturas = [z0 - 1, z1 + 1]
    nucleo = [(z, r(z) - meio) for z in alturas]
    return dict(secoes=[(round(z, 4), round(a, 4), round(g, 4)) for z, a, g in secoes],
                nucleo=[(round(z, 4), round(rr, 4)) for z, rr in nucleo],
                balanco_graus=round(pior, 1), passo_graus=round(torcao_graus / trechos, 2),
                n_secoes=len(secoes),
                sobra_canto_mm=round(max(apot(z) / c - r(z) for z in zs), 2),
                parede_min_mm=parede_min, lados=lados, torcao_graus=torcao_graus)


def amostrar_curva(curva, n=200):
    """(raio, z) em mm de `n + 1` pontos de uma curva de sketch, de baixo para cima.

    Lê a geometria no espaço do modelo (`worldGeometry`): raio = distância ao eixo Z.
    É assim que o vaso confere o balanço da spline que o Fusion fez de verdade.
    """
    ev = curva.worldGeometry.evaluator
    _, t0, t1 = ev.getParameterExtents()
    _, pts = ev.getPointsAtParameters([t0 + (t1 - t0) * i / n for i in range(n + 1)])
    rz = [(math.hypot(q.x, q.y) * 10, q.z * 10) for q in pts]
    return rz if rz[0][1] <= rz[-1][1] else rz[::-1]


# --- desenho do usuário importado (F7) ----------------------------------------
# Logo ou desenho que o USUÁRIO entrega (SVG ou DXF, dele ou licenciado: triagem de
# autoria, caso A de limites.md) vira sketch no Fusion, e daí é o fluxo de sempre de
# extrusão por cor. A skill nunca GERA o SVG: só importa o arquivo que recebeu.
# Cada cor de preenchimento (ou camada do Inkscape, ou layer do DXF) vira um grupo de
# perfis; sem essa informação, tudo vai num grupo só.
_NS = {
    'svg': 'http://www.w3.org/2000/svg',
    'xlink': 'http://www.w3.org/1999/xlink',
    'inkscape': 'http://www.inkscape.org/namespaces/inkscape',
    'sodipodi': 'http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd',
}
for _prefixo, _uri in _NS.items():
    ET.register_namespace('' if _prefixo == 'svg' else _prefixo, _uri)
FORMAS_SVG = ('path', 'rect', 'circle', 'ellipse', 'polygon', 'polyline')
# fora do desenho: definição, recorte, metadado (o Fusion não desenha isso como peça)
_FORA_SVG = ('defs', 'clipPath', 'mask', 'symbol', 'marker', 'pattern', 'metadata', 'title',
             'desc', 'style', 'linearGradient', 'radialGradient', 'filter')
_AVISO_SVG = {
    'text': 'texto no SVG não vira curva no Fusion: converta em curvas (Inkscape: Caminho '
            '→ Objeto para caminho) antes de importar',
    'image': 'imagem (bitmap) no SVG fica de fora: só vetor vira sketch',
    'use': 'elemento <use> (clone) pode não importar: desfaça os clones antes',
}
CORES_SVG = {
    'black': '#000000', 'white': '#ffffff', 'red': '#ff0000', 'green': '#008000',
    'lime': '#00ff00', 'blue': '#0000ff', 'yellow': '#ffff00', 'cyan': '#00ffff',
    'aqua': '#00ffff', 'magenta': '#ff00ff', 'fuchsia': '#ff00ff', 'gray': '#808080',
    'grey': '#808080', 'silver': '#c0c0c0', 'maroon': '#800000', 'olive': '#808000',
    'navy': '#000080', 'purple': '#800080', 'teal': '#008080', 'orange': '#ffa500',
    'pink': '#ffc0cb', 'brown': '#a52a2a', 'gold': '#ffd700',
}
SEM_COR = 'sem_cor'       # chave do grupo sem preenchimento (traço só, degradê, DXF)
DESENHO_MIN_MM = 5.0      # largura mínima do desenho importado


def normalizar_cor(valor):
    """'#ABC', '#aabbcc', 'rgb(10, 20, 30)', 'red' -> '#rrggbb'; 'none' -> 'none'; o resto,
    None (degradê `url(#...)`, `currentColor` sem cor, valor estranho)."""
    if valor is None:
        return None
    v = valor.strip().lower()
    if v in ('none', 'transparent'):
        return 'none'
    if v in CORES_SVG:
        return CORES_SVG[v]
    if re.fullmatch(r'#[0-9a-f]{3}', v):
        return '#' + ''.join(c * 2 for c in v[1:])
    if re.fullmatch(r'#[0-9a-f]{6}', v):
        return v
    m = re.fullmatch(r'rgb\(\s*(\d+)%?\s*,\s*(\d+)%?\s*,\s*(\d+)%?\s*\)', v)
    if m:
        pct = '%' in v
        canais = [round(int(c) * 2.55) if pct else int(c) for c in m.groups()]
        return '#' + ''.join(f'{min(c, 255):02x}' for c in canais)
    return None


def _props_css(texto):
    """'fill: #fff; stroke:none' -> {'fill': '#fff', 'stroke': 'none'}."""
    props = {}
    for item in (texto or '').split(';'):
        if ':' in item:
            k, v = item.split(':', 1)
            props[k.strip().lower()] = v.strip()
    return props


def _regras_css(raiz):
    """Regras simples dos <style> do SVG (`.classe`, `#id`, `elemento`, listas com vírgula):
    {seletor: props}. É o que o Illustrator exporta (`.cls-1{fill:#0a2989;}`)."""
    regras = {}
    for st in raiz.iter():
        if _tag(st) != 'style' or not st.text:
            continue
        css = re.sub(r'/\*.*?\*/', '', st.text, flags=re.DOTALL)
        for seletores, corpo in re.findall(r'([^{}]+)\{([^}]*)\}', css):
            for sel in seletores.split(','):
                regras.setdefault(sel.strip(), {}).update(_props_css(corpo))
    return regras


def _tag(el):
    return el.tag.rsplit('}', 1)[-1] if isinstance(el.tag, str) else ''


def _prop(el, nome, regras):
    """Valor de `nome` declarado no próprio elemento: style > CSS (id > classe > tag) >
    atributo de apresentação. None se não declara (herda do pai)."""
    estilo = _props_css(el.get('style'))
    if nome in estilo:
        return estilo[nome]
    for sel in [f'#{el.get("id")}'] + [f'.{c}' for c in (el.get('class') or '').split()] \
            + [_tag(el)]:
        if nome in regras.get(sel, {}):
            return regras[sel][nome]
    return el.get(nome)


def _formas_svg(raiz):
    """Formas desenháveis do SVG, na ordem do arquivo: [(elemento, cor, camada)], e avisos.

    `cor` é '#rrggbb', 'none' ou None (sem cor conhecida); sem `fill` em lugar nenhum, o
    SVG pinta de preto. `camada` é o rótulo da camada do Inkscape que contém a forma.
    """
    regras = _regras_css(raiz)
    formas, avisos = [], []
    chave_grupo = f'{{{_NS["inkscape"]}}}groupmode'
    chave_rotulo = f'{{{_NS["inkscape"]}}}label'

    def visitar(el, fill, cor_atual, camada):
        tag = _tag(el)
        if tag in _FORA_SVG:
            return
        if tag in _AVISO_SVG:
            if _AVISO_SVG[tag] not in avisos:
                avisos.append(_AVISO_SVG[tag])
            return
        cor_el = _prop(el, 'color', regras)
        cor_atual = cor_el if cor_el and cor_el != 'inherit' else cor_atual
        f = _prop(el, 'fill', regras)
        if f and f != 'inherit':
            fill = cor_atual if f.strip().lower() == 'currentcolor' else f
        for opac in ('opacity', 'fill-opacity'):
            v = _prop(el, opac, regras)
            if v is not None and re.fullmatch(r'0*\.?0*', v.strip()):
                fill = 'none'
        if el.get(chave_grupo) == 'layer':
            camada = el.get(chave_rotulo) or el.get('id') or f'camada_{len(formas)}'
        if tag in FORMAS_SVG:
            formas.append((el, normalizar_cor(fill), camada))
        for filho in el:
            visitar(filho, fill, cor_atual, camada)

    visitar(raiz, '#000000', '#000000', None)
    return formas, avisos


def _chave_da_forma(cor, camada, por_camada):
    if por_camada:
        return camada or SEM_COR
    return cor if cor and cor != 'none' else SEM_COR


def grupos_svg(texto):
    """Grupos de cor de um SVG, na ordem em que aparecem (o que vem depois pinta por cima).

    Duas camadas do Inkscape ou mais: um grupo por camada (a cor é a mais usada nela).
    Senão, um grupo por cor de preenchimento. Forma sem preenchimento (só traço) ou com
    degradê cai em `SEM_COR`, com aviso: o Fusion importa o traço como linha de centro,
    e o contorno fechado vira área cheia.

    Devolve dict(grupos=[dict(chave, cor, camada, elementos)], por='cor'|'camada',
    avisos=[...]).
    """
    raiz = ET.fromstring(texto)
    if _tag(raiz) != 'svg':
        raise ValueError('arquivo não é SVG (raiz não é <svg>)')
    formas, avisos = _formas_svg(raiz)
    if not formas:
        raise ValueError('SVG sem forma desenhável (path, rect, circle, ellipse, polygon, '
                         'polyline)')
    camadas = {c for _, _, c in formas if c}
    por_camada = len(camadas) >= 2
    grupos = {}
    for _, cor, camada in formas:
        chave = _chave_da_forma(cor, camada, por_camada)
        g = grupos.setdefault(chave, dict(chave=chave, cores={}, camada=camada if por_camada
                                          else None, elementos=0))
        g['elementos'] += 1
        if cor and cor != 'none':
            g['cores'][cor] = g['cores'].get(cor, 0) + 1
    if any(cor in (None, 'none') for _, cor, _ in formas):
        avisos.append('forma sem cor de preenchimento (só traço ou degradê): o Fusion importa '
                      'a linha de centro e o contorno fechado vira área cheia; converta o '
                      'traço em caminho (Inkscape: Caminho → Traço para caminho)')
    saida = []
    for g in grupos.values():
        cores = g.pop('cores')
        g['cor'] = max(cores, key=cores.get) if cores else None
        saida.append(g)
    return dict(grupos=saida, por='camada' if por_camada else 'cor', avisos=avisos)


def svg_do_grupo(texto, chave):
    """O SVG só com as formas do grupo `chave` (de `grupos_svg`): mesmo `viewBox`, mesmos
    `<g>` e transformações, para que cada grupo caia no mesmo lugar ao importar."""
    raiz = ET.fromstring(texto)
    formas, _ = _formas_svg(raiz)
    por_camada = len({c for _, _, c in formas if c}) >= 2
    pais = {filho: pai for pai in raiz.iter() for filho in pai}
    manter = {id(el) for el, cor, camada in formas
              if _chave_da_forma(cor, camada, por_camada) == chave}
    if not manter:
        raise ValueError(f'grupo {chave!r} não existe no SVG')
    for el in list(raiz.iter()):
        if (_tag(el) in FORMAS_SVG and id(el) not in manter) or _tag(el) in _AVISO_SVG:
            pais[el].remove(el)
    return ET.tostring(raiz, encoding='unicode')


def escala_desenho(largura_atual, altura_atual, largura_mm):
    """Fator que leva o desenho à `largura_mm` mantendo a proporção: (fator, altura_mm)."""
    if largura_atual <= 0 or altura_atual <= 0:
        raise ValueError('desenho sem área (largura ou altura zero)')
    if largura_mm < DESENHO_MIN_MM:
        raise ValueError(f'LARGURA_MM de {largura_mm} mm: o desenho precisa de pelo menos '
                         f'{DESENHO_MIN_MM:g} mm')
    fator = largura_mm / largura_atual
    return fator, altura_atual * fator


def ponto_no_poligono(p, poligono):
    """True se `p` = (x, y) cai dentro de `poligono` [(x, y), ...] (par-ímpar)."""
    x, y = p
    dentro = False
    n = len(poligono)
    for i in range(n):
        (x1, y1), (x2, y2) = poligono[i], poligono[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            dentro = not dentro
    return dentro


def _area_poligono(poligono):
    n = len(poligono)
    return abs(sum(poligono[i][0] * poligono[(i + 1) % n][1]
                   - poligono[(i + 1) % n][0] * poligono[i][1] for i in range(n))) / 2


def ponto_interno(aneis):
    """Um ponto dentro da região de `aneis` (contorno de fora primeiro, depois os furos).

    Varre linhas horizontais e pega o meio do trecho mais largo entre dois cruzamentos:
    serve para forma côncava (C, L) e com furo, onde o centróide cai fora.
    """
    ys = [p[1] for p in aneis[0]]
    y0, y1 = min(ys), max(ys)
    for frac in (0.5, 0.37, 0.63, 0.25, 0.75, 0.13, 0.87, 0.05, 0.95):
        y = y0 + (y1 - y0) * frac
        xs = []
        for anel in aneis:
            n = len(anel)
            for i in range(n):
                (xa, ya), (xb, yb) = anel[i], anel[(i + 1) % n]
                if (ya > y) != (yb > y):
                    xs.append(xa + (y - ya) * (xb - xa) / (yb - ya))
        xs.sort()
        trechos = [(xs[i + 1] - xs[i], xs[i]) for i in range(0, len(xs) - 1, 2)]
        if trechos:
            largura, x = max(trechos)
            if largura > 1e-9:
                return (x + largura / 2, y)
    raise ValueError('perfil sem área: nenhum ponto interno')


def perfis_cheios(perfis):
    """Quais perfis do sketch são cheios: [bool] para `perfis` = [[contorno, furo, ...]].

    O Fusion divide o desenho em regiões: o furo do "o" também vira perfil. Conta quantos
    contornos de fora (de perfis maiores) cercam um ponto interno de cada perfil: par é
    cheio (0 = forma, 2 = ilha dentro do furo), ímpar é furo. É a regra par-ímpar do SVG;
    em `nonzero` com subcaminhos no mesmo sentido, um furo pode sair cheio no original.
    """
    pontos = [ponto_interno(p) for p in perfis]
    areas = [_area_poligono(p[0]) for p in perfis]
    cheios = []
    for i, pt in enumerate(pontos):
        cerca = sum(1 for j, p in enumerate(perfis)
                    if j != i and areas[j] > areas[i] and ponto_no_poligono(pt, p[0]))
        cheios.append(cerca % 2 == 0)
    return cheios


def encadear(curvas):
    """Polígono fechado a partir dos pontos de cada curva de um laço, na ordem do laço mas
    com sentido qualquer (o Fusion não garante): vira cada curva para emendar na anterior."""
    curvas = [list(c) for c in curvas if c]
    if not curvas:
        return []
    if len(curvas) > 1:
        a, b = curvas[0], curvas[1]
        if min(math.dist(a[0], b[0]), math.dist(a[0], b[-1])) < \
                min(math.dist(a[-1], b[0]), math.dist(a[-1], b[-1])):
            curvas[0] = a[::-1]
    pontos = list(curvas[0])
    for c in curvas[1:]:
        if math.dist(pontos[-1], c[-1]) < math.dist(pontos[-1], c[0]):
            c = c[::-1]
        pontos.extend(c[1:] if math.dist(pontos[-1], c[0]) < 1e-9 else c)
    if len(pontos) > 1 and math.dist(pontos[0], pontos[-1]) < 1e-9:
        pontos.pop()
    return pontos


def traco_dos_perfis(perfis):
    """Traço estimado (mm) de cada mancha: [float], uma por grupo de perfis encostados.

    `perfis` = [dict(area=mm², curvas={id: comprimento_mm})], só os cheios. Perfis que
    dividem uma curva são uma mancha só (duas formas da mesma cor sobrepostas); a curva
    dividida não conta no perímetro. Traço = 2 × área / perímetro: exato numa tira
    comprida, metade do lado num quadrado (estimativa por baixo, erra do lado do aviso),
    a mesma conta do `TRACO_FONTE` (D5).
    """
    pai = list(range(len(perfis)))

    def raiz(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i

    dono = {}
    for i, p in enumerate(perfis):
        for cid in p['curvas']:
            if cid in dono:
                pai[raiz(i)] = raiz(dono[cid])
            else:
                dono[cid] = i
    manchas = {}
    for i, p in enumerate(perfis):
        m = manchas.setdefault(raiz(i), dict(area=0.0, curvas={}))
        m['area'] += p['area']
        for cid, comp in p['curvas'].items():
            usado = m['curvas'].get(cid)
            m['curvas'][cid] = (comp, 1) if usado is None else (comp, usado[1] + 1)
    tracos = []
    for m in manchas.values():
        perimetro = sum(comp for comp, vezes in m['curvas'].values() if vezes == 1)
        if perimetro > 0:
            tracos.append(2 * m['area'] / perimetro)
    return tracos


def aviso_traco_desenho(traco_mm, largura_mm):
    """Nível e texto para o traço mais fino do desenho, com os limites do validar.py
    (PAREDE_AVISO_MM, PAREDE_ERRO_MM): dict(nivel=None|'aviso'|'erro', aviso, largura_sugerida_mm).
    A largura sugerida é a que leva o traço a PAREDE_AVISO_MM, mantida a proporção."""
    if traco_mm is None or traco_mm >= PAREDE_AVISO_MM:
        return dict(nivel=None, aviso=None, largura_sugerida_mm=None)
    sugerida = math.ceil(largura_mm * PAREDE_AVISO_MM / max(traco_mm, 1e-6))
    nivel = 'erro' if traco_mm < PAREDE_ERRO_MM else 'aviso'
    efeito = 'não sai' if nivel == 'erro' else 'pode sumir no slicer'
    return dict(nivel=nivel, largura_sugerida_mm=sugerida,
                aviso=f'traço mais fino do desenho ~{traco_mm:.2f} mm a {largura_mm:g} mm de '
                      f'largura: {efeito}; aumente LARGURA_MM para ~{sugerida} mm ou engrosse '
                      'o traço no arquivo')


def slots_dos_grupos(grupos, cores, cor_padrao, cor_base, slots, uma_cor=False):
    """Slot e filamento de cada grupo do desenho: ([dict(slot, cor)], avisos).

    `cores` leva a chave do grupo (cor do arquivo ou nome da camada) ao filamento do
    catálogo; sem entrada, vale a cor do arquivo (com aviso para passar por
    `cores.py snap`) ou `cor_padrao`. O slot 1 é a base (`cor_base`); grupo com a mesma
    cor de outro divide o slot. `uma_cor` põe tudo num slot, com `cor_padrao`. Recusa
    mais cores que `slots`.
    """
    base = cor_base.lower()
    hex_para_rgb(base)
    mapa, saida, avisos = {base: 1}, [], []
    for g in grupos:
        if uma_cor:
            cor = cor_padrao
        elif g['chave'] in cores:
            cor = cores[g['chave']]
        elif g.get('cor'):
            cor = g['cor']
            avisos.append(f'cor {cor} veio do arquivo: passe por `cores.py snap "{cor}"` e '
                          f'ponha o filamento em CORES[{g["chave"]!r}]')
        else:
            cor = cor_padrao
        cor = cor.lower()
        hex_para_rgb(cor)
        if cor not in mapa:
            mapa[cor] = len(mapa) + 1
        saida.append(dict(slot=mapa[cor], cor=cor))
    if len(mapa) > slots:
        raise ValueError(f'o desenho com a base pede {len(mapa)} cores e só há {slots} slots: '
                         'junte cores em CORES (mesmo filamento = mesmo slot) ou use UMA_COR')
    return saida, avisos


def _aneis_do_perfil(perfil, amostras=8):
    """Laços do perfil como polígonos em mm (sketch), o de fora primeiro."""
    aneis = []
    for laco in perfil.profileLoops:
        curvas = []
        for pc in laco.profileCurves:
            ev = pc.geometry.evaluator
            _, t0, t1 = ev.getParameterExtents()
            n = 1 if pc.geometryType == adsk.core.Curve3DTypes.Line3DCurveType else amostras
            _, pts = ev.getPointsAtParameters([t0 + (t1 - t0) * i / n for i in range(n + 1)])
            curvas.append([(q.x * 10, q.y * 10) for q in pts])
        anel = encadear(curvas)
        if laco.isOuter:
            aneis.insert(0, anel)
        else:
            aneis.append(anel)
    return aneis


def _caixa_do_sketch(sk):
    """(x0, y0, x1, y1) das curvas do sketch, em cm no espaço do sketch."""
    xs, ys = [], []
    for c in sk.sketchCurves:
        bb = c.boundingBox
        for p in (bb.minPoint, bb.maxPoint):
            q = sk.modelToSketchSpace(p)
            xs.append(q.x)
            ys.append(q.y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def importar_desenho(root, arquivo, plano, largura_mm, uma_cor=False):
    """Importa o SVG ou DXF do USUÁRIO como sketch em `plano`, na `largura_mm`, centrado.

    Só para arquivo que o usuário entregou e cuja autoria foi triada (logo dele ou
    licenciado, caso A de limites.md): a skill não gera o desenho. SVG: um sketch por
    grupo de `grupos_svg` (cor de preenchimento ou camada do Inkscape), cada um importado
    de uma cópia do arquivo só com as formas do grupo (`svg_do_grupo`), então todos caem
    no mesmo lugar. DXF: um sketch por layer (`DXF2DImportOptions`), chave = nome da layer.
    `uma_cor` (ou arquivo sem cor) junta tudo num sketch só. Depois, a mesma escala e o
    mesmo deslocamento em todos (`Sketch.copy` para um sketch novo): proporção mantida,
    centro em (0, 0).

    Devolve dict(grupos=[dict(chave, cor, camada, perfis, n_perfis, traco_mm, sketch)],
    bbox_mm, largura_mm, altura_mm, traco_mm, nivel_traco, aviso_traco,
    largura_sugerida_mm, avisos, por). `perfis` (ObjectCollection) leva só os perfis
    cheios (o furo do "o" fica de fora, `perfis_cheios`); a ordem dos grupos é a do
    arquivo: o de depois pinta por cima (`extrudar_grupos` corta o de baixo).
    """
    if not os.path.isfile(arquivo):
        raise FileNotFoundError(f'arquivo do desenho não encontrado: {arquivo!r}')
    tipo = os.path.splitext(arquivo)[1].lower()
    im = adsk.core.Application.get().importManager
    avisos, sketches = [], []
    if tipo == '.svg':
        with open(arquivo, encoding='utf-8') as f:
            texto = f.read()
        info = grupos_svg(texto)
        avisos += info['avisos']
        por = info['por']
        grupos = info['grupos']
        if uma_cor or len(grupos) == 1:
            cores = [g['cor'] for g in grupos if g['cor']]
            grupos = [dict(chave=grupos[0]['chave'] if len(grupos) == 1 else SEM_COR,
                           cor=cores[0] if len(cores) == 1 else None, camada=None,
                           elementos=sum(g['elementos'] for g in grupos))]
            fontes = [arquivo]
            por = 'unico'
        else:
            pasta = tempfile.mkdtemp(prefix='generate-bambu-desenho-')
            fontes = []
            for i, g in enumerate(grupos):
                caminho = os.path.join(pasta, f'grupo_{i + 1}.svg')
                with open(caminho, 'w', encoding='utf-8') as f:
                    f.write(svg_do_grupo(texto, g['chave']))
                fontes.append(caminho)
        try:
            for i, caminho in enumerate(fontes):
                sk = root.sketches.add(plano)
                sk.name = f'desenho_{i + 1}'
                if not im.importToTarget(im.createSVGImportOptions(caminho), sk):
                    raise RuntimeError(f'o Fusion recusou o SVG {caminho!r}')
                sketches.append(sk)
        finally:
            if fontes[0] != arquivo:
                shutil.rmtree(os.path.dirname(fontes[0]), ignore_errors=True)
    elif tipo == '.dxf':
        op = im.createDXF2DImportOptions(arquivo, plano)
        op.isSingleSketchResult = bool(uma_cor)
        if not im.importToTarget(op, root):
            raise RuntimeError(f'o Fusion recusou o DXF {arquivo!r}')
        sketches = [op.results.item(i) for i in range(op.results.count)]
        grupos = [dict(chave=SEM_COR if uma_cor else sk.name, cor=None, camada=sk.name,
                       elementos=sk.sketchCurves.count) for sk in sketches]
        por = 'unico' if uma_cor or len(sketches) == 1 else 'camada'
    else:
        raise ValueError(f'arquivo {os.path.basename(arquivo)!r}: importo só .svg ou .dxf')

    caixas = [(sk, _caixa_do_sketch(sk)) for sk in sketches]
    vazios = [sk.name for sk, cx in caixas if cx is None]
    if len(vazios) == len(caixas):
        raise RuntimeError('o arquivo importou sem nenhuma curva: confira se é vetor')
    x0, y0, _, x1, y1, _ = juntar_caixas((c[0], c[1], 0, c[2], c[3], 0)
                                         for _, c in caixas if c)
    fator, altura_mm = escala_desenho((x1 - x0) * 10, (y1 - y0) * 10, largura_mm)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    m = adsk.core.Matrix3D.create()
    m.setCell(0, 0, fator)
    m.setCell(1, 1, fator)
    m.setCell(2, 2, fator)   # o Fusion só aceita escala uniforme
    m.setCell(0, 3, -cx * fator)
    m.setCell(1, 3, -cy * fator)
    # copia para um sketch novo com a transformação e apaga o importado: no importado,
    # linha e ponto vêm fixos (isFixed) e ponto em (0, 0) fica preso à origem do sketch,
    # e o `move` devolve True sem mexer neles (o quadrado do DXF saía torto)
    escalados = []
    for sk, cx_sk in caixas:
        if cx_sk is None:
            escalados.append(sk)
            continue
        curvas = adsk.core.ObjectCollection.create()
        for c in sk.sketchCurves:
            curvas.add(c)
        novo = root.sketches.add(plano)
        sk.copy(curvas, m, novo)
        nome = sk.name
        sk.deleteMe()
        novo.name = nome
        escalados.append(novo)
    sketches = escalados
    depois = juntar_caixas((c[0], c[1], 0, c[2], c[3], 0)
                           for c in (_caixa_do_sketch(sk) for sk in sketches) if c)
    if abs((depois[3] - depois[0]) * 10 - largura_mm) > 0.01 * largura_mm:
        raise RuntimeError(f'desenho saiu com {(depois[3] - depois[0]) * 10:.2f} mm, não '
                           f'{largura_mm} mm: alguma curva não escalou')

    saida, todos = [], []
    for g, sk in zip(grupos, sketches, strict=True):
        perfis = [sk.profiles.item(i) for i in range(sk.profiles.count)]
        if not perfis:
            avisos.append(f'grupo {g["chave"]!r} sem área fechada: ficou de fora')
            continue
        cheios = [p for p, ok in zip(perfis, perfis_cheios([_aneis_do_perfil(p)
                                                            for p in perfis]), strict=True) if ok]
        dados = []
        colecao = adsk.core.ObjectCollection.create()
        for p in cheios:
            colecao.add(p)
            curvas = {}
            for laco in p.profileLoops:
                for pc in laco.profileCurves:
                    curvas[pc.sketchEntity.entityToken] = pc.sketchEntity.length * 10
            dados.append(dict(area=p.areaProperties().area * 100, curvas=curvas))
        tracos = traco_dos_perfis(dados)
        todos += tracos
        saida.append(dict(chave=g['chave'], cor=g['cor'], camada=g['camada'], perfis=colecao,
                          n_perfis=colecao.count, sketch=sk,
                          traco_mm=round(min(tracos), 2) if tracos else None))
    if not saida:
        raise RuntimeError('nenhum grupo do desenho tem área fechada para extrudar')
    traco = min(todos) if todos else None
    nivel = aviso_traco_desenho(traco, largura_mm)
    meia_a = altura_mm / 2
    return dict(grupos=saida, por=por, avisos=avisos,
                bbox_mm=(-largura_mm / 2, -meia_a, largura_mm / 2, meia_a),
                largura_mm=round(largura_mm, 2), altura_mm=round(altura_mm, 2),
                traco_mm=round(traco, 2) if traco is not None else None,
                nivel_traco=nivel['nivel'], aviso_traco=nivel['aviso'],
                largura_sugerida_mm=nivel['largura_sugerida_mm'])


def extrudar_grupos(comp, grupos_perfis, distancia):
    """Um corpo novo por grupo de perfis, extrudado `distancia` (expressão: 'relevo',
    '-embutido'); depois, o grupo de baixo é cortado pelos de cima (Combine, mantendo as
    ferramentas), na ordem do arquivo: forma que o SVG pinta por cima de outra não
    interfere com ela (a validação 1c cobra). Devolve [[corpos do grupo 1], ...].
    """
    op = adsk.fusion.FeatureOperations
    ext = comp.features.extrudeFeatures
    corpos = []
    for perfis in grupos_perfis:
        ei = ext.createInput(perfis, op.NewBodyFeatureOperation)
        ei.setDistanceExtent(False, adsk.core.ValueInput.createByString(distancia))
        corpos.append(list(ext.add(ei).bodies))
    comb = comp.features.combineFeatures
    for i in range(len(corpos) - 1):
        de_cima = [b for grupo in corpos[i + 1:] for b in grupo]
        novos = []
        for b in corpos[i]:
            tocam = [t for t in de_cima if b.boundingBox.intersects(t.boundingBox)]
            if not tocam:
                novos.append(b)
                continue
            ferramentas = adsk.core.ObjectCollection.create()
            for t in tocam:
                ferramentas.add(t)
            ci = comb.createInput(b, ferramentas)
            ci.operation = op.CutFeatureOperation
            ci.isKeepToolBodies = True
            # com isKeepToolBodies, `bodies` traz também as ferramentas: ficam de fora
            de_fora = {t.entityToken for t in tocam}
            novos += [r for r in comb.add(ci).bodies
                      if r.isValid and r.entityToken not in de_fora]
        corpos[i] = novos
    return corpos


def embutir_grupos(corpo_base, grupos_perfis, profundidade_camadas=EMBUTIDO_CAMADAS):
    """`embutir` para vários grupos de cor (desenho importado): cada grupo vira corpo novo
    descendo `-embutido` do topo de `corpo_base`, os de baixo cortados pelos de cima
    (`extrudar_grupos`), e a base cortada por todos, mantendo as ferramentas. Mesmas
    regras e o mesmo erro de `embutir` se algum perfil passar da parte plana do topo.
    Devolve [[corpos do grupo 1], ...].
    """
    comp = corpo_base.parentComponent
    _parametro_embutido(comp, profundidade_camadas)
    z_topo = corpo_base.boundingBox.maxPoint.z
    vol_antes = corpo_base.volume
    corpos = extrudar_grupos(comp, grupos_perfis, '-embutido')
    ferramentas = adsk.core.ObjectCollection.create()
    vol_novo = 0.0
    for b in (b for grupo in corpos for b in grupo):
        if abs(b.boundingBox.maxPoint.z - z_topo) > 1e-6:
            raise RuntimeError('embutido fora do topo da base: ponha o sketch no plano do topo')
        ferramentas.add(b)
        vol_novo += b.volume
    comb = comp.features.combineFeatures
    ci = comb.createInput(corpo_base, ferramentas)
    ci.operation = adsk.fusion.FeatureOperations.CutFeatureOperation
    ci.isKeepToolBodies = True
    comb.add(ci)
    cortado = vol_antes - corpo_base.volume
    if abs(cortado - vol_novo) > 1e-4 * vol_novo + 1e-6:
        raise RuntimeError(f'embutido de {vol_novo * 1000:.2f} mm³ cortou só {cortado * 1000:.2f}'
                           f' mm³ de {corpo_base.name}: passa da parte plana do topo (curva do '
                           'acabamento ou beira); aumente a margem até a borda')
    return corpos
