"""Cores de filamento: distância perceptual (ΔE2000) e mapeamento dos slots no AMS.

`mapear()` casa cada slot da peça com a bandeja do AMS de cor mais parecida (e mesmo
material), sem repetir bandeja. Quem fornece as bandejas é o `status.py --salvar`, que
só lê a impressora; este módulo não fala com ela.

O catálogo `~/.generate-bambu/cores.json` (ao lado do config.json) lista os carretéis do
usuário: [{"nome": "Jade White", "material": "PLA", "cor": "#FFFFFF"}, ...]. Sem ele vale
`CATALOGO_PADRAO` (Bambu PLA Basic). O agente escolhe as cores do modelo daqui, pelo nome,
e uma cor livre vira o filamento mais parecido (`mais_proximo`, ΔE2000 em Lab):

    python cores.py listar [--material PLA]
    python cores.py nome "Jade White" "Black"
    python cores.py snap "#e8b647" "#2d6a4f" [--material PLA]
    python cores.py iniciar [--forcar]     # grava o padrão em cores.json para editar

Stdlib pura.
"""

import argparse
import difflib
import itertools
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# ΔE2000 acima disto a diferença salta aos olhos em filamento.
DELTA_E_DIFERENTE = 12.0
# Material errado pesa mais que qualquer diferença de cor.
PENALIDADE_MATERIAL = 1000.0
AMS_VELHO_S = 3600
ARQUIVO_AMS = "ams.json"
ARQUIVO_CATALOGO = "cores.json"
# ΔE2000 até aqui é o mesmo filamento (diferença de arredondamento do hex, invisível).
DELTA_E_MESMA = 2.0

# Bambu PLA Basic, hex da tabela de cores da Bambu Lab. É o que a loja vende, não o que o
# usuário tem: `cores.py iniciar` copia para cores.json, e ele apaga o que não tiver.
CATALOGO_PADRAO = [
    {"nome": nome, "material": "PLA", "cor": cor}
    for nome, cor in (
        ("Jade White", "#FFFFFF"),
        ("Black", "#000000"),
        ("Light Gray", "#D1D3D5"),
        ("Gray", "#8E9089"),
        ("Silver", "#A6A9AA"),
        ("Red", "#C12E1F"),
        ("Orange", "#FF6A13"),
        ("Yellow", "#F4EE2A"),
        ("Sunflower Yellow", "#FEC600"),
        ("Bambu Green", "#00AE42"),
        ("Mistletoe Green", "#3F8E43"),
        ("Cyan", "#0086D6"),
        ("Blue", "#0A2989"),
        ("Purple", "#5E43B7"),
        ("Magenta", "#EC008C"),
        ("Pink", "#F55A74"),
        ("Brown", "#9D432C"),
        ("Beige", "#F7E6DE"),
        ("Gold", "#E4BD68"),
    )
]
_HEX = re.compile(r"#?([0-9A-Fa-f]{6})(?:[0-9A-Fa-f]{2})?")


def normalizar_hex(cor):
    """'e8b647', '#E8B647' ou '#e8b647ff' → '#E8B647'. ValueError se não for hex de cor."""
    m = _HEX.fullmatch(str(cor).strip())
    if not m:
        raise ValueError(f"cor inválida: {cor!r}; use #RRGGBB")
    return "#" + m.group(1).upper()


def _canal_linear(c):
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_para_lab(cor):
    """#RRGGBB (ou RRGGBBAA) → L*a*b* (D65)."""
    texto = cor.lstrip("#")
    r, g, b = (_canal_linear(int(texto[i:i + 2], 16)) for i in (0, 2, 4))
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(lab1, lab2):
    """CIEDE2000 entre dois L*a*b*."""
    l1, a1, b1 = lab1
    l2, a2, b2 = lab2
    c1, c2 = math.hypot(a1, b1), math.hypot(a2, b2)
    cm = (c1 + c2) / 2
    g = 0.5 * (1 - math.sqrt(cm ** 7 / (cm ** 7 + 25 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if c1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if c2p else 0.0
    dl, dc = l2 - l1, c2p - c1p
    if c1p * c2p == 0:
        dh = 0.0
    elif abs(h2p - h1p) <= 180:
        dh = h2p - h1p
    else:
        dh = h2p - h1p - 360 if h2p > h1p else h2p - h1p + 360
    dhh = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dh / 2))
    lm, cmp_ = (l1 + l2) / 2, (c1p + c2p) / 2
    if c1p * c2p == 0:
        hm = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hm = (h1p + h2p) / 2
    else:
        hm = (h1p + h2p + 360) / 2 if h1p + h2p < 360 else (h1p + h2p - 360) / 2
    t = (1 - 0.17 * math.cos(math.radians(hm - 30)) + 0.24 * math.cos(math.radians(2 * hm))
         + 0.32 * math.cos(math.radians(3 * hm + 6)) - 0.20 * math.cos(math.radians(4 * hm - 63)))
    sl = 1 + 0.015 * (lm - 50) ** 2 / math.sqrt(20 + (lm - 50) ** 2)
    sc = 1 + 0.045 * cmp_
    sh = 1 + 0.015 * cmp_ * t
    rt = (-2 * math.sqrt(cmp_ ** 7 / (cmp_ ** 7 + 25 ** 7))
          * math.sin(math.radians(60 * math.exp(-(((hm - 275) / 25) ** 2)))))
    return math.sqrt((dl / sl) ** 2 + (dc / sc) ** 2 + (dhh / sh) ** 2
                     + rt * (dc / sc) * (dhh / sh))


def distancia(cor1, cor2):
    """ΔE2000 entre duas cores #RRGGBB."""
    return delta_e(hex_para_lab(cor1), hex_para_lab(cor2))


def _custo(slot, bandeja):
    if bandeja.get("vazia") or not bandeja.get("cor"):
        return None
    custo = distancia(slot["cor"], bandeja["cor"])
    material = slot.get("material")
    if material and (bandeja.get("material") or "").casefold() != material.casefold():
        custo += PENALIDADE_MATERIAL
    return custo


def mapear(slots, bandejas):
    """Melhor bandeja para cada slot, sem repetir. Força bruta: até 4 slots × 16 bandejas.

    slots: [{"slot": "slot1", "cor": "#RRGGBB", "material": "PLA" (opcional)}].
    Devolve {"mapa": {"slot1": 3, ...}, "faltando": [...], "delta_e": {"slot1": 2.1}}.
    Slot cuja melhor bandeja passa de DELTA_E_DIFERENTE (ou tem outro material) vai
    para "faltando", com a bandeja sugerida para trocar o carretel.
    """
    cheias = [b for b in bandejas if not b.get("vazia") and b.get("cor")]
    melhor, escolha = None, None
    n = min(len(slots), len(cheias))
    for combinacao in itertools.permutations(cheias, n):
        custos = [_custo(s, b) for s, b in zip(slots, combinacao, strict=False)]
        total = sum(custos) + PENALIDADE_MATERIAL * 10 * (len(slots) - n)
        if melhor is None or total < melhor:
            melhor, escolha = total, combinacao
    escolha = list(escolha or ())
    mapa, faltando, deltas = {}, [], {}
    usadas = {b["slot"] for b in escolha}
    livres = sorted(b["slot"] for b in bandejas if b["slot"] not in usadas)
    for i, s in enumerate(slots):
        bandeja = escolha[i] if i < len(escolha) else None
        custo = _custo(s, bandeja) if bandeja else None
        if bandeja is not None:
            mapa[s["slot"]] = bandeja["slot"]
            deltas[s["slot"]] = round(custo % PENALIDADE_MATERIAL, 1)
        if bandeja is None or custo > DELTA_E_DIFERENTE:
            destino = bandeja["slot"] if bandeja else (livres.pop(0) if livres else None)
            if bandeja is None and destino is not None:
                mapa[s["slot"]] = destino
            faltando.append({"slot": s["slot"], "cor": s["cor"],
                             "material": s.get("material"), "colocar_na_bandeja": destino})
    return {"mapa": mapa, "faltando": faltando, "delta_e": deltas}


def caminho_ams(config_arquivo):
    return Path(config_arquivo).with_name(ARQUIVO_AMS)


def gravar_ams(bandejas, caminho, gravar):
    """Foto das bandejas para o fatiar usar sem falar com a impressora."""
    gravar(caminho, {"data": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "bandejas": bandejas})


def ler_ams(caminho, agora=None):
    """(bandejas, idade em segundos). FileNotFoundError se nunca foi salvo."""
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    data = datetime.fromisoformat(dados["data"])
    agora = agora or datetime.now(timezone.utc)
    return dados["bandejas"], (agora - data).total_seconds()


def _do_material(catalogo, material):
    if not material:
        return list(catalogo)
    return [c for c in catalogo if (c.get("material") or "").casefold() == material.casefold()]


def por_nome(nome, catalogo, material=None):
    """Filamento do catálogo pelo nome ("Jade White" ou "PLA Jade White"), ou None.

    Maiúsculas e espaços sobrando não contam.
    """
    alvo = " ".join(str(nome).split()).casefold()
    for c in _do_material(catalogo, material):
        nomes = {c["nome"].casefold(), f"{c.get('material') or ''} {c['nome']}".strip().casefold()}
        if alvo in nomes:
            return dict(c)
    return None


def nomes_parecidos(nome, catalogo, n=3):
    """Até n nomes do catálogo escritos de forma parecida, para quem errou a grafia."""
    nomes = [c["nome"] for c in catalogo]
    por_dobra = {x.casefold(): x for x in nomes}
    achados = difflib.get_close_matches(str(nome).casefold(), list(por_dobra), n=n, cutoff=0.5)
    return [por_dobra[x] for x in achados]


def mais_proximo(cor, catalogo, material=None):
    """Snap de um hex livre para o filamento de cor mais parecida (ΔE2000 em Lab).

    Devolve {"nome", "material", "cor", "delta_e", "no_catalogo"}, em que `no_catalogo` diz
    se a cor pedida já é a do filamento (ΔE ≤ DELTA_E_MESMA); None se não há filamento
    do material. ValueError se `cor` não for hex.
    """
    cor = normalizar_hex(cor)
    candidatos = _do_material(catalogo, material)
    if not candidatos:
        return None
    perto = min(candidatos, key=lambda c: distancia(cor, c["cor"]))
    diferenca = distancia(cor, perto["cor"])
    return {"nome": perto["nome"], "material": perto.get("material"),
            "cor": normalizar_hex(perto["cor"]), "delta_e": round(diferenca, 1),
            "no_catalogo": diferenca <= DELTA_E_MESMA}


def nome_no_catalogo(cor, material, catalogo):
    """Nome do carretel do catálogo mais parecido, se estiver perto o bastante."""
    perto = mais_proximo(cor, catalogo, material)
    return perto["nome"] if perto and perto["delta_e"] <= DELTA_E_DIFERENTE else None


def caminho_catalogo(config_arquivo):
    return Path(config_arquivo).with_name(ARQUIVO_CATALOGO)


def _valido(item):
    if not (isinstance(item, dict) and item.get("nome") and item.get("cor")):
        return None
    try:
        return {**item, "cor": normalizar_hex(item["cor"])}
    except ValueError:
        return None


def _ler_arquivo(caminho):
    """(filamentos válidos, quantos descartados, erro de leitura ou None)."""
    try:
        dados = json.loads(Path(caminho).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as erro:
        return [], 0, str(erro)
    if not isinstance(dados, list):
        return [], 0, "precisa ser uma lista JSON ([{...}, ...])"
    validos = [v for v in map(_valido, dados) if v]
    return validos, len(dados) - len(validos), None


def ler_catalogo(config_arquivo):
    """Filamentos de cores.json; [] se ele não existe ou não dá para ler."""
    return _ler_arquivo(caminho_catalogo(config_arquivo))[0]


def catalogo(config_arquivo):
    """(filamentos, origem, aviso): cores.json do usuário ou, sem ele, CATALOGO_PADRAO.

    origem é "usuario" ou "padrao"; aviso diz o que foi ignorado (None se nada).
    """
    caminho = caminho_catalogo(config_arquivo)
    padrao = [dict(c) for c in CATALOGO_PADRAO]
    if not caminho.is_file():
        return padrao, "padrao", None
    validos, descartados, erro = _ler_arquivo(caminho)
    if not validos:
        motivo = erro or "nenhum filamento com nome e cor #RRGGBB"
        return padrao, "padrao", f"{caminho} ignorado ({motivo}): usei o catálogo padrão"
    aviso = (f"{descartados} item(ns) de {caminho} sem nome ou cor #RRGGBB, ignorado(s)"
             if descartados else None)
    return validos, "usuario", aviso


def conferir_cores(cores_pedidas, filamentos, material=None):
    """Snap de cada hex, com o aviso pronto quando a cor não é de filamento nenhum."""
    resultado = []
    for cor in cores_pedidas:
        perto = mais_proximo(cor, filamentos, material)
        item = {"pedida": normalizar_hex(cor), "filamento": perto}
        if perto is None:
            item["aviso"] = f"nenhum filamento {material} no catálogo"
        elif not perto["no_catalogo"]:
            nome = " ".join(filter(None, (perto["material"], perto["nome"])))
            item["aviso"] = (f"{item['pedida']} não é cor de filamento do catálogo: o mais "
                             f"perto é {nome} {perto['cor']} (ΔE {perto['delta_e']})")
        resultado.append(item)
    return resultado


def main(argv=None):
    import config

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    comandos = parser.add_subparsers(dest="comando", required=True)
    p_listar = comandos.add_parser("listar", help="filamentos do catálogo")
    p_listar.add_argument("--material")
    p_nome = comandos.add_parser("nome", help="hex de cada filamento pelo nome")
    p_nome.add_argument("nomes", nargs="+")
    p_nome.add_argument("--material")
    p_snap = comandos.add_parser("snap", help="filamento mais parecido com cada hex")
    p_snap.add_argument("cores", nargs="+")
    p_snap.add_argument("--material")
    p_iniciar = comandos.add_parser("iniciar", help="grava o catálogo padrão em cores.json")
    p_iniciar.add_argument("--forcar", action="store_true", help="sobrescreve o que existe")
    args = parser.parse_args(argv)

    arquivo_config = config.caminho_config()
    caminho = caminho_catalogo(arquivo_config)
    if args.comando == "iniciar":
        if caminho.is_file() and not args.forcar:
            config.imprimir_json({"erro": f"{caminho} já existe; use --forcar para trocar"})
            return 2
        config.gravar_json(caminho, CATALOGO_PADRAO)
        config.imprimir_json({"arquivo": str(caminho), "filamentos": len(CATALOGO_PADRAO)})
        return 0

    filamentos, origem, aviso = catalogo(arquivo_config)
    saida = {"arquivo": str(caminho), "origem": origem}
    if aviso:
        saida["aviso"] = aviso
    codigo = 0
    if args.comando == "listar":
        saida["filamentos"] = _do_material(filamentos, args.material)
    elif args.comando == "nome":
        saida["filamentos"], saida["nao_encontrados"] = [], []
        for nome in args.nomes:
            achado = por_nome(nome, filamentos, args.material)
            if achado:
                saida["filamentos"].append(achado)
            else:
                saida["nao_encontrados"].append(
                    {"nome": nome, "parecidos": nomes_parecidos(nome, filamentos)})
                codigo = 2
    else:
        try:
            saida["cores"] = conferir_cores(args.cores, filamentos, args.material)
        except ValueError as erro:
            config.imprimir_json({"erro": str(erro)})
            return 2
    config.imprimir_json(saida)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
