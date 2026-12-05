"""Agrupa os objetos de um .3mf exportado pelo Fusion: um objeto por slot do AMS.

Por que existe: o Fusion exporta um <object> por corpo. Texto extrudado vira
um corpo por letra, e corpos que não se tocam não podem ser unidos com Combine.
Sem agrupar, "OBRIGADO" chega ao Bambu Studio como 7 objetos, e cada letra
pede um clique de filamento.

Regra de agrupamento: o nome do corpo começa com "slotN_", com N de 1 ao número
de slots da impressora (slot1_base, slot3_texto_B...). Todos os corpos com o mesmo
"slotN" viram um objeto só, com várias cascas (shells) — válido em 3MF e lido
normalmente pelo slicer. Corpo sem prefixo slotN_ é recusado: nome de corpo é
contrato do fluxo, e RE_SLOT e RE_COR são a fonte única dele.

Cor: grava basematerials por objeto e colorgroup por triângulo — o Bambu
Studio só reconhece a segunda forma em 3MF que não foi feito por ele.

Duas metades: ler_slots_fusion() entende o arquivo do Fusion e montar_3mf()
grava um 3MF a partir de slots, venha a malha de onde vier.

Stdlib pura. Roda DENTRO do Fusion: cole este arquivo inteiro no começo do
script do passo 3 e chame agrupar_por_slot(). Também roda fora do Fusion.
"""

import re
import zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

NS_CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NS_MAT = "http://schemas.microsoft.com/3dmanufacturing/material/2015/02"
APLICACAO = "generate-bambu 3.2.0"
MAX_SLOTS = 4
PREFIXO_COR = "cor_"
RE_SLOT = re.compile(r"^slot(0|[1-9]\d*)_.+$")
# bubble_ é o prefixo antigo: peças já salvas continuam válidas.
RE_COR = re.compile(r"^(?:cor|bubble)_(#[0-9a-f]{6})$")
_RE_SLOT_AGRUPADO = re.compile(r"^slot(0|[1-9]\d*)$")

_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model" '
    'ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
    '</Types>')
_RELS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
    '</Relationships>')


def _tabela_de_cores(raiz):
    """{id_do_recurso: [cor, cor, ...]} para colorgroup e basematerials."""
    t = {}
    for cg in raiz.iter(f"{{{NS_MAT}}}colorgroup"):
        t[cg.get("id")] = [c.get("color") for c in cg.iter(f"{{{NS_MAT}}}color")]
    for bm in raiz.iter(f"{{{NS_CORE}}}basematerials"):
        t[bm.get("id")] = [b.get("displaycolor") for b in bm.iter(f"{{{NS_CORE}}}base")]
    return t


_IDENTIDADE = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0]


def _matriz(txt):
    """Transform 3MF (12 números, linha a linha) -> lista 3×4; vazio é identidade.

    Convenção 3MF (vetor-linha): p' = p·M, com m00 m01 m02 m10 ... m30 m31 m32.
    """
    if not txt:
        return list(_IDENTIDADE)
    m = [float(x) for x in txt.split()]
    if len(m) != 12:
        raise ValueError(f"transform com {len(m)} números, esperava 12: {txt!r}")
    return m


def _compor(filho, pai):
    """filho·pai: aplicar o resultado é aplicar filho e depois pai."""
    c = []
    for i in range(4):
        for j in range(3):
            v = sum(filho[i * 3 + k] * pai[k * 3 + j] for k in range(3))
            c.append(v + pai[9 + j] if i == 3 else v)
    return c


def _aplicar(m, p):
    x, y, z = p
    return (x * m[0] + y * m[3] + z * m[6] + m[9],
            x * m[1] + y * m[4] + z * m[7] + m[10],
            x * m[2] + y * m[5] + z * m[8] + m[11])


def _recusar_dtd(bruto):
    # 3MF vem de arquivo do usuário: recusa DTD/entidades (expansão de entidades).
    if b"<!DOCTYPE" in bruto or b"<!ENTITY" in bruto:
        raise ValueError("3dmodel.model com DTD/entidades não é aceito")


def _conferir_fechada(tris):
    """Toda aresta usada exatamente 2 vezes, em sentidos opostos."""
    usos = {}
    for a, b, c in tris:
        for u, v in ((a, b), (b, c), (c, a)):
            usos[(u, v)] = usos.get((u, v), 0) + 1
    for (u, v), n in usos.items():
        if n != 1 or usos.get((v, u), 0) != 1:
            return False
    return True


def _volume(verts, tris):
    s = 0.0
    for a, b, c in tris:
        (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = verts[a], verts[b], verts[c]
        s += (x1 * (y2 * z3 - y3 * z2) - x2 * (y1 * z3 - y3 * z1)
              + x3 * (y1 * z2 - y2 * z1))
    return s / 6.0


def ler_slots_fusion(entrada, agrupado=False, max_slots=MAX_SLOTS):
    """Lê o 3MF do Fusion e agrupa as malhas por slot.

    Devolve (slots, avisos). Cada slot é um dict com slot ("slot1"), cor, verts,
    tris e corpos, em ordem de N. Levanta ValueError se algum corpo não tiver
    prefixo slotN_, se N sair de 1 a max_slots, se corpos do mesmo slot tiverem
    cores diferentes, ou se a unidade não for milímetro.
    agrupado=True lê um arquivo que já passou por aqui: lá o nome é só "slotN".
    """
    padrao = _RE_SLOT_AGRUPADO if agrupado else RE_SLOT
    with zipfile.ZipFile(entrada) as z:
        bruto = z.read("3D/3dmodel.model")
    _recusar_dtd(bruto)
    raiz = ET.fromstring(bruto)

    unidade = raiz.get("unit", "millimeter")
    if unidade != "millimeter":
        raise ValueError(f"unidade {unidade!r}: o fluxo exige millimeter")

    cores = _tabela_de_cores(raiz)
    objetos = {obj.get("id"): obj for obj in raiz.iter(f"{{{NS_CORE}}}object")}

    def nome_de(obj):
        return obj.get("name") or f"objeto{obj.get('id')}"

    # Cada instância é (objeto com malha, matriz acumulada, nome do corpo).
    # Resolve a partir do <build>: objeto com <components> desce em cada
    # componente compondo p · M_componente · M_pai. Malha sem prefixo herda o
    # nome do pai mais próximo que tenha.
    instancias, referenciados = [], set()

    def resolver(oid, m, herdado, pilha):
        if oid in pilha:
            raise ValueError(f"ciclo de componentes no objeto {oid}")
        obj = objetos.get(oid)
        if obj is None:
            raise ValueError(f"objeto {oid} referenciado e inexistente")
        referenciados.add(oid)
        nome = nome_de(obj)
        if padrao.match(nome):
            herdado = nome
        if obj.find(f"{{{NS_CORE}}}mesh") is not None:
            instancias.append((obj, m, herdado or nome))
            return
        comps = obj.find(f"{{{NS_CORE}}}components")
        if comps is None:
            return
        for c in comps.iter(f"{{{NS_CORE}}}component"):
            resolver(c.get("objectid"),
                     _compor(_matriz(c.get("transform")), m), herdado, pilha | {oid})

    for it in raiz.iter(f"{{{NS_CORE}}}item"):
        resolver(it.get("objectid"), _matriz(it.get("transform")), None, frozenset())
    # Malha solta (fora do build e de qualquer componente): lida como sempre.
    for oid, obj in objetos.items():
        if oid not in referenciados and obj.find(f"{{{NS_CORE}}}mesh") is not None:
            instancias.append((obj, _matriz(None), nome_de(obj)))

    grupos, sem_slot, fora, avisos = {}, [], [], []
    for obj, mat, nome in instancias:
        malha = obj.find(f"{{{NS_CORE}}}mesh")
        m = padrao.match(nome)
        if not m:
            sem_slot.append(nome)
            continue
        if not 1 <= int(m.group(1)) <= max_slots:
            fora.append(nome)
            continue
        slot = f"slot{int(m.group(1))}"
        vs = [_aplicar(mat, (float(v.get("x")), float(v.get("y")), float(v.get("z"))))
              for v in malha.iter(f"{{{NS_CORE}}}vertex")]
        ts = [(int(t.get("v1")), int(t.get("v2")), int(t.get("v3")))
              for t in malha.iter(f"{{{NS_CORE}}}triangle")]
        if any(not 0 <= v < len(vs) for t in ts for v in t):
            raise ValueError(f"{nome}: triângulo com vértice fora da malha")
        lista = cores.get(obj.get("pid"), [])
        idx = int(obj.get("pindex") or 0)
        cor = lista[idx] if idx < len(lista) else None
        g = grupos.setdefault(slot, {"verts": [], "tris": [], "cores": set(),
                                     "corpos": []})
        off = len(g["verts"])
        g["verts"].extend(vs)
        g["tris"].extend((a + off, b + off, c + off) for a, b, c in ts)
        if cor:
            g["cores"].add(cor.upper())
        g["corpos"].append(nome)

    if sem_slot and agrupado:
        raise ValueError("objetos fora do contrato slotN: " + ", ".join(sem_slot)
                         + " — este .3mf não saiu do passo 3")
    if sem_slot:
        raise ValueError("corpos sem prefixo slotN_: " + ", ".join(sem_slot)
                         + " — renomeie no modelador e exporte de novo")
    if fora:
        raise ValueError(f"slot fora de 1 a {max_slots}: " + ", ".join(fora)
                         + f" — a impressora tem {max_slots} slots")
    if not grupos:
        raise ValueError("nenhum objeto com malha no arquivo")

    slots = []
    for s in sorted(grupos, key=lambda n: int(n[4:])):
        g = grupos[s]
        if len(g["cores"]) > 1:
            raise ValueError(f"{s}: corpos com cores diferentes {sorted(g['cores'])}"
                             " — um slot é um filamento")
        cor = sorted(g["cores"])[0] if g["cores"] else None
        slots.append({"slot": s, "cor": cor, "verts": g["verts"], "tris": g["tris"],
                      "corpos": g["corpos"]})
    return slots, avisos


def montar_3mf(slots, saida, aplicacao=APLICACAO, avisos=(), max_slots=MAX_SLOTS):
    """Grava um 3MF com um objeto por slot e devolve o relatório.

    slots: lista de dicts com slot, cor (#RRGGBBAA ou None), verts, tris e corpos,
    como devolve ler_slots_fusion(). avisos entra no relatório, que traz unidade,
    objetos (slot, cor, nº de corpos, nº de triângulos, volume, fechada) e avisos.
    """
    avisos = list(avisos)
    if not slots:
        raise ValueError("nenhum slot para gravar")
    if len(slots) > max_slots:
        raise ValueError(f"{len(slots)} slots: a impressora tem {max_slots}")

    relatorio = []
    partes = ['<?xml version="1.0" encoding="UTF-8"?>',
              f'<model unit="millimeter" xml:lang="en-US" xmlns="{NS_CORE}" '
              f'xmlns:m="{NS_MAT}">',
              f'<metadata name="Application">{escape(aplicacao)}</metadata>',
              '<resources>', '<basematerials id="1">']
    cores = [s["cor"] or "#CCCCCCFF" for s in slots]
    for s, cor in zip(slots, cores, strict=True):
        if cor in ("#A0A0A0FF", "#CCCCCCFF"):
            avisos.append(f"{s['slot']}: cinza padrão — algum corpo ficou sem"
                          f" cor {PREFIXO_COR}#rrggbb")
        partes.append(f'<base name="{s["slot"]}" displaycolor="{cor}"/>')
    partes.append('</basematerials>')
    # Cor também POR TRIÂNGULO: é o que o Bambu Studio lê num 3MF de terceiro
    # (abre o diálogo "Standard 3mf Import color" e cria os filamentos com as
    # cores certas). Só basematerials no objeto ele ignora — testado.
    partes.append('<m:colorgroup id="100">')
    partes.extend(f'<m:color color="{cor}"/>' for cor in cores)
    partes.append('</m:colorgroup>')
    for i, s in enumerate(slots):
        partes.append(f'<object id="{i + 2}" type="model" pid="1" pindex="{i}" '
                      f'name="{s["slot"]}">')
        partes.append('<mesh><vertices>')
        partes.extend(f'<vertex x="{x:.6f}" y="{y:.6f}" z="{z:.6f}"/>'
                      for x, y, z in s["verts"])
        partes.append('</vertices><triangles>')
        partes.extend(f'<triangle v1="{a}" v2="{b}" v3="{c}" pid="100" p1="{i}"/>'
                      for a, b, c in s["tris"])
        partes.append('</triangles></mesh></object>')
        fechada = _conferir_fechada(s["tris"])
        if not fechada:
            avisos.append(f"{s['slot']}: malha não fechada — corrija a geometria no modelador")
        relatorio.append({"slot": s["slot"], "cor": cores[i], "corpos": len(s["corpos"]),
                          "triangulos": len(s["tris"]),
                          "volume_mm3": round(abs(_volume(s["verts"], s["tris"])), 2),
                          "fechada": fechada})
    partes.append('</resources><build>')
    partes.extend(f'<item objectid="{i + 2}"/>' for i in range(len(slots)))
    partes.append('</build></model>')

    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("_rels/.rels", _RELS)
        z.writestr("3D/3dmodel.model", "\n".join(partes))

    return {"arquivo": saida, "unidade": "millimeter", "objetos": relatorio,
            "avisos": avisos,
            "tudo_fechado": all(o["fechada"] for o in relatorio)}


def agrupar_por_slot(entrada, saida=None, aplicacao=APLICACAO, max_slots=MAX_SLOTS):
    """Lê o 3MF do Fusion e reescreve com um objeto por slotN.

    entrada: .3mf exportado pelo Fusion. saida: caminho final (padrão: o mesmo).
    Devolve o relatório de montar_3mf(). Levanta ValueError nos casos de
    ler_slots_fusion() e com mais de max_slots slots.
    """
    slots, avisos = ler_slots_fusion(entrada, max_slots=max_slots)
    return montar_3mf(slots, saida or entrada, aplicacao, avisos, max_slots)
