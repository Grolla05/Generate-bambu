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

3D Builds (claude.ai): o 3MF dele não tem nome slotN_ nem appearance. O slot é o
extrusor de cada peça, em Metadata/model_settings.config, e a cor vem de fora
(a linha "in these filaments: 1 is #ffffff, ..." do exportador). Quem lê é
ler_slots_3dbuilds(); agrupar_por_slot() escolhe o leitor pelo conteúdo.

Imprimibilidade: imprimibilidade() procura o que o slicer não avisa (parede fina,
corpo flutuando, balanço, base pequena, detalhe menor que a camada, slot minúsculo).
Só avisa: o relatório traz a lista em "imprimibilidade", separada de "avisos".
bandas_de_cor() conta as camadas com mais de uma cor e as trocas de filamento.

Stdlib pura. Roda DENTRO do Fusion: cole este arquivo inteiro no começo do
script do passo 3 e chame agrupar_por_slot(). Também roda fora do Fusion.
"""

import math
import re
import zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

NS_CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NS_MAT = "http://schemas.microsoft.com/3dmanufacturing/material/2015/02"
APLICACAO = "generate-bambu 4.0.0"
MAX_SLOTS = 4
PREFIXO_COR = "cor_"
RE_SLOT = re.compile(r"^slot(0|[1-9]\d*)_.+$")
# bubble_ é o prefixo antigo: peças já salvas continuam válidas.
RE_COR = re.compile(r"^(?:cor|bubble)_(#[0-9a-f]{6})$")
_RE_SLOT_AGRUPADO = re.compile(r"^slot(0|[1-9]\d*)$")

# Imprimibilidade: valores de referencias/fdm-a1.md (bico 0,4 mm, camada 0,12 mm).
CAMADA_MM = 0.12
PAREDE_AVISO_MM = 0.8       # 2 linhas do bico: abaixo disso o slicer pode sumir com a forma
PAREDE_ERRO_MM = 0.4        # menos que uma linha: não sai
ILHA_MIN_MM2 = 4.0          # pingo do "i": ilha pequena descola
BASE_MIN_MM = 15.0          # base menor que 15 × 15 mm: brim
ESBELTEZ_MAX = 4.0          # altura / lado da base: acima disso pode tombar
BALANCO_AVISO_GRAUS = 46.0  # a partir da vertical; 45° imprime limpo
BALANCO_SUPORTE_GRAUS = 60.0
BALANCO_MIN_MM2 = 1.0       # menos que isso é ruído de tesselação
APOIO_AVISO = 0.95
APOIO_ERRO = 0.5
VOLUME_PURGA_MM3 = 140.0    # um slot menor que a purga gasta mais na torre que na peça
_TOL_Z = 0.01
_CELULAS_MAX = 120_000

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
                                     "corpos": [], "malhas": []})
        off = len(g["verts"])
        g["verts"].extend(vs)
        g["tris"].extend((a + off, b + off, c + off) for a, b, c in ts)
        if cor:
            g["cores"].add(cor.upper())
        g["corpos"].append(nome)
        g["malhas"].append((nome, vs, ts))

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
                      "corpos": g["corpos"], "malhas": g["malhas"]})
    return slots, avisos


def cores_do_texto(texto):
    """Extrusor -> cor, de "1=#ffffff,2=#0a2989" ou da linha do exportador do 3D Builds."""
    pares = re.findall(r"\b(\d+)\s*(?:=|is)\s*(#[0-9a-fA-F]{6})\b", texto)
    cores = {int(n): cor.upper() for n, cor in pares}
    if not cores or len(cores) != len(set(pares)):
        raise ValueError(f"cores ilegíveis ou repetidas em {texto!r}: use 1=#rrggbb,2=#rrggbb")
    return cores


def eh_3dbuilds(entrada):
    """O 3D Builds grava a configuração do Bambu e a do Prusa no mesmo arquivo."""
    with zipfile.ZipFile(entrada) as z:
        return {"Metadata/model_settings.config",
                "Metadata/Slic3r_PE_model.config"} <= set(z.namelist())


def ler_slots_3dbuilds(entrada, cores=None, max_slots=MAX_SLOTS):
    """Lê o 3MF do 3D Builds e agrupa as malhas pelo extrusor de cada peça.

    cores: dict extrusor -> "#RRGGBB" (ver cores_do_texto). Sem ele, vale a cor do
    próprio arquivo, que só existe na peça de uma cor. Devolve (slots, avisos),
    como ler_slots_fusion(). Levanta ValueError com unidade diferente de mm, extrusor
    fora de 1 a max_slots, slot sem cor ou com duas cores.
    """
    with zipfile.ZipFile(entrada) as z:
        bruto = z.read("3D/3dmodel.model")
        ajustes = z.read("Metadata/model_settings.config")
    _recusar_dtd(bruto)
    _recusar_dtd(ajustes)
    raiz = ET.fromstring(bruto)
    unidade = raiz.get("unit", "millimeter")
    if unidade != "millimeter":
        raise ValueError(f"unidade {unidade!r}: o fluxo exige millimeter")

    # Sem extrusor declarado (arquivo de uma cor), a peça usa o 1.
    extrusor = {}
    for objeto in ET.fromstring(ajustes).iter("object"):
        for parte in objeto.findall("part"):
            meta = (parte.find("metadata[@key='extruder']"),
                    objeto.find("metadata[@key='extruder']"))
            valor = next((m.get("value") for m in meta if m is not None), "1")
            extrusor[parte.get("id")] = int(valor)

    do_arquivo = _tabela_de_cores(raiz)
    objetos = {obj.get("id"): obj for obj in raiz.iter(f"{{{NS_CORE}}}object")}
    grupos = {}

    def resolver(oid, m, pilha):
        if oid in pilha:
            raise ValueError(f"ciclo de componentes no objeto {oid}")
        obj = objetos.get(oid)
        if obj is None:
            raise ValueError(f"objeto {oid} referenciado e inexistente")
        malha = obj.find(f"{{{NS_CORE}}}mesh")
        if malha is None:
            for c in obj.iter(f"{{{NS_CORE}}}component"):
                resolver(c.get("objectid"),
                         _compor(_matriz(c.get("transform")), m), pilha | {oid})
            return
        nome = obj.get("name") or f"objeto{oid}"
        n = extrusor.get(oid, 1)
        if not 1 <= n <= max_slots:
            raise ValueError(f"{nome}: extrusor {n} fora de 1 a {max_slots} — a impressora tem "
                             f"{max_slots} slots; exporte menos cores por placa")
        lista = do_arquivo.get(obj.get("pid"), [])
        idx = int(obj.get("pindex") or 0)
        cor = cores.get(n) if cores else (lista[idx] if idx < len(lista) else None)
        if not cor:
            raise ValueError(f"{nome}: sem cor para o extrusor {n} — passe --cores com a linha "
                             "de filamentos que o exportador do 3D Builds imprimiu")
        vs = [_aplicar(m, (float(v.get("x")), float(v.get("y")), float(v.get("z"))))
              for v in malha.iter(f"{{{NS_CORE}}}vertex")]
        ts = [(int(t.get("v1")), int(t.get("v2")), int(t.get("v3")))
              for t in malha.iter(f"{{{NS_CORE}}}triangle")]
        if any(not 0 <= v < len(vs) for t in ts for v in t):
            raise ValueError(f"{nome}: triângulo com vértice fora da malha")
        g = grupos.setdefault(n, {"verts": [], "tris": [], "cores": set(),
                                  "corpos": [], "malhas": []})
        off = len(g["verts"])
        g["verts"].extend(vs)
        g["tris"].extend((a + off, b + off, c + off) for a, b, c in ts)
        # #RRGGBB e #RRGGBBFF são a mesma cor
        g["cores"].add((cor.upper() + "FF")[:9])
        g["corpos"].append(nome)
        g["malhas"].append((nome, vs, ts))

    for item in raiz.iter(f"{{{NS_CORE}}}item"):
        resolver(item.get("objectid"), _matriz(item.get("transform")), frozenset())
    if not grupos:
        raise ValueError("nenhum objeto com malha no arquivo")

    slots = []
    for n in sorted(grupos):
        g = grupos[n]
        if len(g["cores"]) > 1:
            raise ValueError(f"slot{n}: peças com cores diferentes {sorted(g['cores'])}"
                             " — um slot é um filamento")
        slots.append({"slot": f"slot{n}", "cor": g["cores"].pop(), "verts": g["verts"],
                      "tris": g["tris"], "corpos": g["corpos"], "malhas": g["malhas"]})
    return slots, []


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
            "tudo_fechado": all(o["fechada"] for o in relatorio),
            "imprimibilidade": imprimibilidade(slots)}


# ---------------------------------------------------------------- imprimibilidade


def _problema(codigo, nivel, slot, corpo, msg):
    return {"codigo": codigo, "nivel": nivel, "slot": slot, "corpo": corpo, "msg": msg}


def _normal_e_area(p1, p2, p3):
    ux, uy, uz = p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]
    vx, vy, vz = p3[0] - p1[0], p3[1] - p1[1], p3[2] - p1[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    norma = math.sqrt(nx * nx + ny * ny + nz * nz)
    if norma == 0:
        return None, 0.0
    return (nx / norma, ny / norma, nz / norma), norma / 2


def _dentro(px, py, t):
    (ax, ay), (bx, by), (cx, cy) = t
    d1 = (px - bx) * (ay - by) - (ax - bx) * (py - by)
    d2 = (px - cx) * (by - cy) - (bx - cx) * (py - cy)
    d3 = (px - ax) * (cy - ay) - (cx - ax) * (py - ay)
    negativo = d1 < -1e-9 or d2 < -1e-9 or d3 < -1e-9
    positivo = d1 > 1e-9 or d2 > 1e-9 or d3 > 1e-9
    return not (negativo and positivo)


def _amostras(p1, p2, p3):
    """Centro do triângulo e um ponto perto de cada vértice."""
    cx, cy = (p1[0] + p2[0] + p3[0]) / 3, (p1[1] + p2[1] + p3[1]) / 3
    return [(cx, cy)] + [((p[0] + 2 * cx) / 3, (p[1] + 2 * cy) / 3) for p in (p1, p2, p3)]


class _Tampos:
    """Faces horizontais viradas para cima, por altura: onde um corpo pode apoiar."""

    def __init__(self, corpos):
        self.por_z = {}
        for i, (_, _, vs, ts) in enumerate(corpos):
            for a, b, c in ts:
                n, area = _normal_e_area(vs[a], vs[b], vs[c])
                if n and n[2] > 0.999 and area > 0:
                    chave = round(vs[a][2] / _TOL_Z)
                    tri = tuple((vs[k][0], vs[k][1]) for k in (a, b, c))
                    self.por_z.setdefault(chave, []).append((i, tri))

    def apoia(self, px, py, z, corpo):
        chave = round(z / _TOL_Z)
        for k in (chave - 1, chave, chave + 1):
            for i, tri in self.por_z.get(k, ()):
                if i != corpo and _dentro(px, py, tri):
                    return True
        return False


def _secao(vs, ts, z, res):
    """Grade (linhas de bits) da seção do corpo no plano z, por par-ímpar."""
    segmentos = []
    for a, b, c in ts:
        pts = (vs[a], vs[b], vs[c])
        cruz = []
        for p, q in ((pts[0], pts[1]), (pts[1], pts[2]), (pts[2], pts[0])):
            if (p[2] - z) * (q[2] - z) < 0:
                t = (z - p[2]) / (q[2] - p[2])
                cruz.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
        if len(cruz) == 2:
            segmentos.append(cruz)
    if not segmentos:
        return None
    xs = [x for s in segmentos for x, _ in s]
    ys = [y for s in segmentos for _, y in s]
    x0, y0 = min(xs) - 2 * res, min(ys) - 2 * res
    nx = int((max(xs) - x0) / res) + 3
    ny = int((max(ys) - y0) / res) + 3
    grade = []
    for j in range(ny):
        yc = y0 + (j + 0.5) * res
        cortes = sorted(
            p[0] + (yc - p[1]) * (q[0] - p[0]) / (q[1] - p[1])
            for p, q in segmentos if (p[1] - yc) * (q[1] - yc) < 0
        )
        linha = bytearray(nx)
        for k in range(0, len(cortes) - 1, 2):
            i0 = max(0, int((cortes[k] - x0) / res + 0.5))
            i1 = min(nx, int((cortes[k + 1] - x0) / res + 0.5))
            linha[i0:i1] = b"\x01" * max(0, i1 - i0)
        grade.append(linha)
    return grade


def _distancias(grade, alvo):
    """Distância chanfrada 3-4 (em células × 3) de cada célula até a mais próxima != alvo."""
    ny, nx = len(grade), len(grade[0])
    inf = 1 << 30
    d = [[inf if grade[j][i] == alvo else 0 for i in range(nx)] for j in range(ny)]
    for j in range(ny):
        for i in range(nx):
            if d[j][i]:
                v = d[j][i]
                if i:
                    v = min(v, d[j][i - 1] + 3)
                if j:
                    v = min(v, d[j - 1][i] + 3)
                    if i:
                        v = min(v, d[j - 1][i - 1] + 4)
                    if i + 1 < nx:
                        v = min(v, d[j - 1][i + 1] + 4)
                d[j][i] = v
    for j in range(ny - 1, -1, -1):
        for i in range(nx - 1, -1, -1):
            if d[j][i]:
                v = d[j][i]
                if i + 1 < nx:
                    v = min(v, d[j][i + 1] + 3)
                if j + 1 < ny:
                    v = min(v, d[j + 1][i] + 3)
                    if i + 1 < nx:
                        v = min(v, d[j + 1][i + 1] + 4)
                    if i:
                        v = min(v, d[j + 1][i - 1] + 4)
                d[j][i] = v
    return d


def _perde_na_abertura(grade, raio):
    """Células que somem ao abrir (erodir e dilatar) a seção com `raio` células."""
    limite = 3 * raio
    dentro = _distancias(grade, 1)
    sobra = [bytearray(1 if v > limite else 0 for v in linha) for linha in dentro]
    ate_sobra = _distancias(sobra, 0)
    return sum(
        1 for j, linha in enumerate(grade) for i, v in enumerate(linha)
        if v and ate_sobra[j][i] > limite
    )


def _ilhas(grade):
    """Tamanho (células) de cada região ligada da seção."""
    ny, nx = len(grade), len(grade[0])
    visto = [bytearray(nx) for _ in range(ny)]
    tamanhos = []
    for j in range(ny):
        for i in range(nx):
            if grade[j][i] and not visto[j][i]:
                pilha, n = [(j, i)], 0
                visto[j][i] = 1
                while pilha:
                    y, x = pilha.pop()
                    n += 1
                    for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                        if 0 <= yy < ny and 0 <= xx < nx and grade[yy][xx] \
                                and not visto[yy][xx]:
                            visto[yy][xx] = 1
                            pilha.append((yy, xx))
                tamanhos.append(n)
    return tamanhos


def _espessura(slot, nome, vs, ts, z0, z1):
    """Parede/traço fino e ilha pequena na seção do meio do corpo."""
    xs, ys = [v[0] for v in vs], [v[1] for v in vs]
    area_caixa = (max(xs) - min(xs) + 1) * (max(ys) - min(ys) + 1)
    res = max(0.1, math.sqrt(area_caixa / _CELULAS_MAX))
    grade = _secao(vs, ts, (z0 + z1) / 2 + 1e-4, res)
    if not grade:
        return []
    problemas, celula = [], res * res
    total = sum(sum(linha) for linha in grade) * celula
    minimo = max(0.5, 0.02 * total)

    def perdido(limite):
        return _perde_na_abertura(grade, max(1, round(limite / 2 / res))) * celula

    # Quem não perde nada na abertura maior também não perde na menor.
    fino = perdido(PAREDE_AVISO_MM)
    if fino >= minimo:
        finissimo = perdido(PAREDE_ERRO_MM)
        limite, nivel, area = ((PAREDE_ERRO_MM, "erro", finissimo) if finissimo >= minimo
                               else (PAREDE_AVISO_MM, "aviso", fino))
        problemas.append(_problema(
            "parede_fina", nivel, slot, nome,
            f"{nome}: ~{area:.1f} mm² com parede ou traço abaixo de {limite} mm"
            + (" — não sai" if nivel == "erro" else " — pode sumir no slicer; engrosse")))
    pequenas = [n * celula for n in _ilhas(grade) if n * celula < ILHA_MIN_MM2]
    if pequenas:
        problemas.append(_problema(
            "ilha_pequena", "aviso", slot, nome,
            f"{nome}: {len(pequenas)} ilha(s) de menos de {ILHA_MIN_MM2:.0f} mm² "
            f"(menor {min(pequenas):.1f} mm²) — descola fácil"))
    return problemas


def problema_apoio(slot, nome, fracao, altura_mm):
    """Item "flutuando" quando menos de APOIO_AVISO do fundo está apoiado, ou None.

    `fracao` é a parte apoiada do fundo (0 a 1), `altura_mm` a distância até a mesa.
    A mesma conta e o mesmo texto da validação 1c do Fusion e de blender_3mf.validar()
    (o teste cobra): abaixo de APOIO_ERRO é erro.
    """
    if fracao >= APOIO_AVISO:
        return None
    nivel = "erro" if fracao < APOIO_ERRO else "aviso"
    return _problema(
        "flutuando", nivel, slot, nome,
        f"{nome}: {100 * (1 - fracao):.0f}% do fundo sem apoio a "
        f"{altura_mm:.2f} mm da mesa — imprime no ar")


def area_do_fundo(verts, tris):
    """(z0, área em mm²) das faces horizontais viradas para baixo no z mínimo do corpo."""
    if not verts or not tris:
        return 0.0, 0.0
    z0, area = min(v[2] for v in verts), 0.0
    for a, b, c in tris:
        p1, p2, p3 = verts[a], verts[b], verts[c]
        n, area_tri = _normal_e_area(p1, p2, p3)
        if n and n[2] < -0.999 and abs((p1[2] + p2[2] + p3[2]) / 3 - z0) < _TOL_Z:
            area += area_tri
    return z0, area


def contato_mesa(corpos, camada=CAMADA_MM):
    """Área que adere à mesa: faces viradas para baixo a menos de meia camada do z mínimo.

    `corpos` é uma lista de (slot, nome, verts, tris). Devolve {area_mm2, lados_mm,
    altura_mm}; `lados_mm` é a caixa da área de contato em x e y. Peça que toca a mesa
    num ponto ou numa aresta (esfera, toro, cone de ponta) dá área e lados zero.
    """
    zs = [v[2] for _, _, vs, _ in corpos for v in vs]
    if not zs:
        return {"area_mm2": 0.0, "lados_mm": [0.0, 0.0], "altura_mm": 0.0}
    zmin, zmax = min(zs), max(zs)
    seno = math.sin(math.radians(BALANCO_AVISO_GRAUS))
    area, pts = 0.0, []
    for _, _, vs, ts in corpos:
        for a, b, c in ts:
            p1, p2, p3 = vs[a], vs[b], vs[c]
            if (p1[2] + p2[2] + p3[2]) / 3 - zmin >= camada / 2:
                continue
            n, area_tri = _normal_e_area(p1, p2, p3)
            if n and n[2] < -seno:
                area += area_tri
                pts += [p1, p2, p3]
    lados = [0.0, 0.0]
    if pts:
        lados = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in (0, 1)]
    return {"area_mm2": round(area, 2), "lados_mm": [round(v, 2) for v in lados],
            "altura_mm": round(zmax - zmin, 2)}


def problemas_da_base(contato):
    """Avisos de base pequena e de peça que pode tombar, a partir de contato_mesa()."""
    lado_x, lado_y = contato["lados_mm"]
    menor, altura = min(lado_x, lado_y), contato["altura_mm"]
    if altura <= 0:
        return []
    problemas = []
    if menor <= 0:
        problemas.append(_problema(
            "base_pequena", "aviso", None, None,
            "a peça toca a mesa só num ponto ou numa aresta — descola; aplaine a base"
            " (no Blender, aplainar_base) ou apoie num disco"))
    elif menor < BASE_MIN_MM:
        problemas.append(_problema(
            "base_pequena", "aviso", None, None,
            f"base de {lado_x:.0f} × {lado_y:.0f} mm ({contato['area_mm2']:.0f} mm²)"
            " — use brim"))
    if menor > 0 and altura / menor > ESBELTEZ_MAX:
        problemas.append(_problema(
            "pode_tombar", "aviso", None, None,
            f"{altura:.0f} mm de altura sobre base de {menor:.0f} mm — pode tombar;"
            " use brim ou alargue a base"))
    return problemas


def imprimibilidade(slots, camada=CAMADA_MM):
    """Lista do que pode sair mal na impressão. Não bloqueia: o agente decide.

    Cada item: {codigo, nivel ("aviso" ou "erro"), slot, corpo, msg}. Usa as malhas
    por corpo de ler_slots_fusion() quando existem; senão, o slot é um corpo só.
    """
    corpos = []
    for s in slots:
        for nome, vs, ts in s.get("malhas") or [(s["slot"], s["verts"], s["tris"])]:
            if vs and ts:
                corpos.append((s["slot"], nome, vs, ts))
    if not corpos:
        return []
    zmin = min(v[2] for _, _, vs, _ in corpos for v in vs)
    tampos = _Tampos(corpos)
    problemas = []
    seno_aviso = math.sin(math.radians(BALANCO_AVISO_GRAUS))
    seno_suporte = math.sin(math.radians(BALANCO_SUPORTE_GRAUS))

    for i, (slot, nome, vs, ts) in enumerate(corpos):
        z0, z1 = min(v[2] for v in vs), max(v[2] for v in vs)
        if z1 - z0 < 2 * camada:
            problemas.append(_problema(
                "detalhe_fino", "aviso", slot, nome,
                f"{nome}: {z1 - z0:.2f} mm de altura, menos de 2 camadas de {camada} mm"
                " — some ou sai falhado"))
        fundo, apoiado, balanco, suporte = 0.0, 0.0, 0.0, 0.0
        for a, b, c in ts:
            p1, p2, p3 = vs[a], vs[b], vs[c]
            n, area = _normal_e_area(p1, p2, p3)
            if not n or n[2] >= -seno_aviso:
                continue
            zc = (p1[2] + p2[2] + p3[2]) / 3
            if zc - zmin < camada / 2:  # encosta na mesa: conta em contato_mesa()
                continue
            horizontal = n[2] < -0.999
            if horizontal and abs(zc - z0) < _TOL_Z:
                fundo += area
            amostras = _amostras(p1, p2, p3) if horizontal else []
            apoio = sum(tampos.apoia(x, y, zc, i) for x, y in amostras) / 4 if amostras else 0
            if horizontal and abs(zc - z0) < _TOL_Z:
                apoiado += area * apoio
            livre = area * (1 - apoio)
            balanco += livre
            if -n[2] > seno_suporte:
                suporte += livre
        if fundo > 0 and z0 - zmin >= camada / 2:
            item = problema_apoio(slot, nome, apoiado / fundo, z0 - zmin)
            if item:
                problemas.append(item)
        if balanco >= BALANCO_MIN_MM2:
            dica = ("precisa de suporte" if suporte >= BALANCO_MIN_MM2
                    else "sai, mais feio embaixo")
            problemas.append(_problema(
                "balanco", "aviso", slot, nome,
                f"{nome}: {balanco:.1f} mm² de face virada para baixo a mais de "
                f"{BALANCO_AVISO_GRAUS - 1:.0f}° da vertical — {dica}"))
        problemas += _espessura(slot, nome, vs, ts, z0, z1)

    problemas += problemas_da_base(contato_mesa(corpos, camada))
    if len(slots) > 1:
        for s in slots:
            volume = abs(_volume(s["verts"], s["tris"]))
            if volume < VOLUME_PURGA_MM3:
                problemas.append(_problema(
                    "slot_minusculo", "aviso", s["slot"], None,
                    f"{s['slot']}: {volume:.0f} mm³, menos que a purga de uma troca "
                    f"(~{VOLUME_PURGA_MM3:.0f} mm³) — junte com outro slot se a cor não importar"))
    return problemas


def bandas_de_cor(slots, camada=CAMADA_MM):
    """Faixas de z por slot, camadas com mais de uma cor e trocas mínimas de filamento.

    A mesma conta da validação 1c do Fusion, feita na malha: o slot está numa altura
    quando algum triângulo dele cruza essa altura. Vale para objeto com pedaços
    soltos (Blender) e para 3MF já agrupado, onde a caixa do slot enganaria.
    Devolve {camadas, camadas_multicor, trocas_estimadas, faixas_z}, z em mm.
    """
    faixas = {}
    for s in slots:
        vs, juntas = s["verts"], []
        for z0, z1 in sorted((min(vs[i][2] for i in t), max(vs[i][2] for i in t))
                             for t in s["tris"]):
            if z1 - z0 < 1e-9:
                continue
            if juntas and z0 <= juntas[-1][1] + 1e-6:
                juntas[-1][1] = max(juntas[-1][1], z1)
            else:
                juntas.append([z0, z1])
        if juntas:
            faixas[s["slot"]] = juntas
    por_camada = []
    if faixas:
        z_base = min(f[0][0] for f in faixas.values())
        n_cam = round((max(f[-1][1] for f in faixas.values()) - z_base) / camada)
        por_camada = [{s for s, fx in faixas.items()
                       if any(z0 < z_base + (k + 0.5) * camada < z1 for z0, z1 in fx)}
                      for k in range(n_cam)]
    custo = {None: 0}    # menor nº de trocas terminando em cada cor
    for cs in por_camada:
        if cs:
            custo = {e: min(t + len(cs) - (c is None or c in cs) + (e == c and len(cs) > 1)
                            for c, t in custo.items())
                     for e in cs}
    return {
        "camadas": len(por_camada),
        "camadas_multicor": sum(len(c) > 1 for c in por_camada),
        "trocas_estimadas": min(custo.values()),
        "faixas_z": {s: [[round(z0, 3), round(z1, 3)] for z0, z1 in fx]
                     for s, fx in faixas.items()},
    }


def agrupar_por_slot(entrada, saida=None, aplicacao=APLICACAO, max_slots=MAX_SLOTS,
                     cores=None):
    """Lê o 3MF do modelador e reescreve com um objeto por slotN.

    entrada: .3mf do Fusion, do Blender ou do 3D Builds. saida: caminho final (padrão: o
    mesmo). cores: extrusor -> "#RRGGBB", só para o 3D Builds (ver ler_slots_3dbuilds).
    Devolve o relatório de montar_3mf(). Levanta ValueError nos casos de
    ler_slots_fusion() ou ler_slots_3dbuilds() e com mais de max_slots slots.
    """
    if eh_3dbuilds(entrada):
        slots, avisos = ler_slots_3dbuilds(entrada, cores, max_slots)
    elif cores:
        raise ValueError("--cores só vale para o 3MF do 3D Builds; nos outros a cor "
                         "vem da appearance do corpo")
    else:
        slots, avisos = ler_slots_fusion(entrada, max_slots=max_slots)
    return montar_3mf(slots, saida or entrada, aplicacao, avisos, max_slots)
