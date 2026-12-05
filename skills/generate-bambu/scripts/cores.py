"""Cores de filamento: distância perceptual (ΔE2000) e mapeamento dos slots no AMS.

`mapear()` casa cada slot da peça com a bandeja do AMS de cor mais parecida (e mesmo
material), sem repetir bandeja. Quem fornece as bandejas é o `status.py --salvar`, que
só lê a impressora; este módulo não fala com ela.

O catálogo opcional `~/.generate-bambu/cores.json` dá nome aos carretéis do usuário:
[{"nome": "Jade White", "material": "PLA", "cor": "#FFFFFF"}, ...]. Stdlib pura.
"""

import itertools
import json
import math
from datetime import datetime, timezone
from pathlib import Path

# ΔE2000 acima disto a diferença salta aos olhos em filamento.
DELTA_E_DIFERENTE = 12.0
# Material errado pesa mais que qualquer diferença de cor.
PENALIDADE_MATERIAL = 1000.0
AMS_VELHO_S = 3600
ARQUIVO_AMS = "ams.json"
ARQUIVO_CATALOGO = "cores.json"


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


def nome_no_catalogo(cor, material, catalogo):
    """Nome do carretel do catálogo mais parecido, se estiver perto o bastante."""
    candidatos = [c for c in catalogo
                  if not material or (c.get("material") or "").casefold() == material.casefold()]
    if not candidatos:
        return None
    perto = min(candidatos, key=lambda c: distancia(cor, c["cor"]))
    return perto["nome"] if distancia(cor, perto["cor"]) <= DELTA_E_DIFERENTE else None


def ler_catalogo(config_arquivo):
    caminho = Path(config_arquivo).with_name(ARQUIVO_CATALOGO)
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []
    return [c for c in dados if isinstance(c, dict) and c.get("cor") and c.get("nome")] \
        if isinstance(dados, list) else []
