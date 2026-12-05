"""Fatiamento por PrusaSlicer e CuraEngine: saída em G-code, conferida como no Bambu.

`processar()` lê o .3mf agrupado da skill (um objeto por slot), monta a entrada de cada
fatiador, chama o CLI, lê tempo, gramas e camada dos comentários do G-code e confere
camada e número de filamentos antes de devolver o relatório no mesmo formato do
fatiar.py. Stdlib pura.
"""

import math
import re
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import quoteattr

DIAMETRO_MM = 1.75
DENSIDADE_PLA = 1.24          # g/cm³, para converter metro de filamento em grama (Cura)
_SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ErroGcode(ValueError):
    """O fatiador não gerou G-code utilizável ou o resultado não bate com a peça."""


# ------------------------------------------------------------------ entradas


def stl_binario(verts, tris):
    """STL binário (stdlib) de uma malha."""
    partes = [b"generate-bambu".ljust(80, b"\0"), struct.pack("<I", len(tris))]
    for a, b, c in tris:
        p1, p2, p3 = verts[a], verts[b], verts[c]
        u = [p2[i] - p1[i] for i in range(3)]
        v = [p3[i] - p1[i] for i in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        norma = math.sqrt(sum(x * x for x in n)) or 1.0
        partes.append(struct.pack("<12fH", *(x / norma for x in n), *p1, *p2, *p3, 0))
    return b"".join(partes)


def _base_em_zero(slots):
    zmin = min(v[2] for s in slots for v in s["verts"])
    return [[(x, y, z - zmin) for x, y, z in s["verts"]] for s in slots]


def projeto_prusa(slots, saida):
    """3MF do PrusaSlicer: um objeto, um volume por slot, cada volume no seu extrusor."""
    verts_por_slot = _base_em_zero(slots)
    vertices, triangulos, volumes = [], [], []
    for i, (s, vs) in enumerate(zip(slots, verts_por_slot, strict=True), 1):
        off, primeiro = len(vertices), len(triangulos)
        vertices += vs
        triangulos += [(a + off, b + off, c + off) for a, b, c in s["tris"]]
        volumes.append((primeiro, len(triangulos) - 1, s["slot"], i))
    modelo = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<model unit="millimeter" xml:lang="en-US" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">',
        "<resources><object id=\"1\" type=\"model\"><mesh><vertices>",
        *(f'<vertex x="{x:.6f}" y="{y:.6f}" z="{z:.6f}"/>' for x, y, z in vertices),
        "</vertices><triangles>",
        *(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in triangulos),
        "</triangles></mesh></object></resources>",
        '<build><item objectid="1"/></build></model>',
    ]
    config = ['<?xml version="1.0" encoding="UTF-8"?>', "<config>", '<object id="1">',
              '<metadata type="object" key="name" value="peca"/>']
    for primeiro, ultimo, nome, extrusor in volumes:
        config += [f'<volume firstid="{primeiro}" lastid="{ultimo}">',
                   f'<metadata type="volume" key="name" value={quoteattr(nome)}/>',
                   f'<metadata type="volume" key="extruder" value="{extrusor}"/>',
                   "</volume>"]
    config += ["</object>", "</config>"]
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8"?>\n'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" '
                   'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="model" '
                   'ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
                   "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8"?>\n'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" '
                   'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
                   "</Relationships>")
        z.writestr("3D/3dmodel.model", "\n".join(modelo))
        z.writestr("Metadata/Slic3r_PE_model.config", "\n".join(config))


def comando_prusa(exe, projeto, saida, perfis, centro):
    comando = [str(exe), "--export-gcode", "--output", str(saida),
               "--center", f"{centro[0]:.1f},{centro[1]:.1f}"]
    for perfil in perfis:
        comando += ["--load", str(perfil)]
    return comando + [str(projeto)]


def comando_cura(exe, stls, saida, definicao, ajustes):
    comando = [str(exe), "slice", "-v", "-j", str(definicao), "-o", str(saida)]
    for chave, valor in (ajustes or {}).items():
        comando += ["-s", f"{chave}={valor}"]
    for extrusor, stl in enumerate(stls):
        comando += [f"-e{extrusor}", "-l", str(stl)]
    return comando


# ------------------------------------------------------------------ leitura do G-code


def _segundos(texto):
    """'1d 2h 3m 4s' → segundos."""
    unidades = {"d": 86400, "h": 3600, "m": 60, "s": 1}
    return sum(int(n) * unidades[u] for n, u in re.findall(r"(\d+)\s*([dhms])", texto))


def _numeros(texto):
    return [float(x) for x in re.findall(r"[-+]?\d+(?:\.\d+)?", texto)]


def gramas_de_metros(metros, diametro=DIAMETRO_MM, densidade=DENSIDADE_PLA):
    area_mm2 = math.pi * (diametro / 2) ** 2
    return round(metros * 1000 * area_mm2 * densidade / 1000, 2)


def ler_gcode(caminho):
    """{tempo_s, peso_g, camada_mm, camadas, gramas: [por extrusor]} dos comentários."""
    tempo = camada = camadas = None
    gramas, metros = [], []
    with open(caminho, encoding="utf-8", errors="replace") as arquivo:
        for linha in arquivo:
            if not linha.startswith(";"):
                continue
            texto = linha[1:].strip()
            baixo = texto.lower()
            if baixo.startswith("estimated printing time (normal mode)"):
                tempo = _segundos(texto.split("=", 1)[1])
            elif baixo.startswith("time:"):
                tempo = int(_numeros(texto)[0])
            elif baixo.startswith("filament used [g]"):
                gramas = _numeros(texto.split("=", 1)[1])
            elif baixo.startswith("filament used:"):
                metros = _numeros(texto.split(":", 1)[1])
            elif baixo.startswith("layer_height =") or baixo.startswith("layer height:"):
                camada = _numeros(texto)[0]
            elif baixo.startswith("layer_count:"):
                camadas = int(_numeros(texto)[0])
    if not gramas and metros:
        gramas = [gramas_de_metros(m) for m in metros]
    return {"tempo_s": tempo, "peso_g": round(sum(gramas), 2) if gramas else None,
            "camada_mm": camada, "camadas": camadas, "gramas": gramas}


# ------------------------------------------------------------------ fluxo


def recusar_bambu_multicor(nome_slicer, config, slots):
    """Prusa e Cura não controlam o AMS: G-code multicor numa Bambu não imprime certo."""
    import config as cfg

    modelo = config["maquina"].get("modelo")
    if modelo in cfg.MAQUINAS and len(slots) > 1:
        raise ErroGcode(
            f"{nome_slicer} não comanda o AMS da {modelo}: peça de {len(slots)} cores numa "
            "Bambu Lab precisa de slicer.nome bambu ou orca. Com uma cor só, este caminho "
            "funciona.")


def conferir(resumo, camada, slots):
    if resumo["tempo_s"] is None:
        raise ErroGcode("O G-code não traz o tempo estimado: o fatiador falhou no meio?")
    if resumo["camada_mm"] is not None and abs(resumo["camada_mm"] - camada) > 1e-6:
        raise ErroGcode(f"Camada {resumo['camada_mm']} mm no G-code; o perfil pede {camada} mm.")
    usados = [g for g in resumo["gramas"] if g > 0]
    if resumo["gramas"] and len(usados) != len(slots):
        raise ErroGcode(f"{len(usados)} filamentos usados para {len(slots)} slots.")


def processar(entrada, config, nome_slicer, exe, *, executar=subprocess.run,
              ler_slots=None):
    """Do .3mf agrupado ao G-code conferido. Devolve o relatório."""
    from agrupar_3mf import ler_slots_fusion

    entrada = Path(entrada)
    maquina, secao = config["maquina"], config.get("slicer") or {}
    slots, avisos = (ler_slots or ler_slots_fusion)(entrada, agrupado=True,
                                                    max_slots=maquina["slots"])
    recusar_bambu_multicor(nome_slicer, config, slots)
    camada = float(secao.get("camada_mm") or 0.12)
    destino = entrada.parent / "_fatiados" / entrada.stem
    destino.mkdir(parents=True, exist_ok=True)
    final = destino / f"{entrada.stem}.gcode"
    with tempfile.TemporaryDirectory(dir=destino) as temporario:
        pasta = Path(temporario)
        saida = pasta / "saida.gcode"
        if nome_slicer == "prusa":
            perfis = secao.get("perfis") or []
            if not perfis:
                raise ErroGcode("Falta slicer.perfis: exporte os .ini da impressora, do "
                                "filamento e do processo no PrusaSlicer e liste-os.")
            projeto = pasta / "peca.3mf"
            projeto_prusa(slots, projeto)
            centro = (maquina["mesa_mm"] / 2, maquina["mesa_mm"] / 2)
            comando = comando_prusa(exe, projeto, saida, perfis, centro)
        else:
            definicao = secao.get("definicao")
            if not definicao:
                raise ErroGcode("Falta slicer.definicao: o .def.json da impressora no Cura.")
            stls = []
            for s, vs in zip(slots, _base_em_zero(slots), strict=True):
                stl = pasta / f"{s['slot']}.stl"
                stl.write_bytes(stl_binario(vs, s["tris"]))
                stls.append(stl)
            ajustes = {"layer_height": camada, **(secao.get("ajustes") or {})}
            comando = comando_cura(exe, stls, saida, definicao, ajustes)
        try:
            processo = executar(comando, cwd=pasta, capture_output=True, timeout=600,
                                check=False, creationflags=_SEM_JANELA)
        except (OSError, subprocess.TimeoutExpired) as erro:
            raise ErroGcode(f"Não foi possível executar {nome_slicer}: {erro}") from erro
        if processo.returncode != 0 or not saida.is_file():
            detalhe = (getattr(processo, "stderr", b"") or b"")[-400:]
            if isinstance(detalhe, bytes):
                detalhe = detalhe.decode("utf-8", "replace")
            raise ErroGcode(f"{nome_slicer} recusou o fatiamento (código "
                            f"{processo.returncode}): {detalhe.strip() or 'sem mensagem'}")
        resumo = ler_gcode(saida)
        conferir(resumo, camada, slots)
        saida.replace(final)
    gramas = resumo["gramas"] or [None] * len(slots)
    return {
        "arquivo": str(final),
        "slicer": nome_slicer,
        "tempo_s": resumo["tempo_s"],
        "peso_g": resumo["peso_g"],
        "camadas": resumo["camadas"],
        "camada_mm": resumo["camada_mm"] or camada,
        "dimensoes_mm": None,
        "filamentos": [{"slot": s["slot"], "cor": s["cor"], "g": g}
                       for s, g in zip(slots, gramas, strict=False)],
        "avisos": avisos + ([] if nome_slicer == "prusa" else
                            ["Cura informa metros: gramas estimadas para PLA de 1,75 mm."]),
    }
