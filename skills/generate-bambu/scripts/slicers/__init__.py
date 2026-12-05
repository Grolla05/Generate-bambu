"""Fatiadores além do Bambu Studio: OrcaSlicer, PrusaSlicer e Cura (CuraEngine).

Escolha em `slicer.nome` na configuração (`bambu`, o padrão, `orca`, `prusa` ou `cura`).

- **bambu** e **orca**: o mesmo projeto nativo 3MF e os mesmos perfis BBL; o Orca é um
  fork do Bambu Studio e aceita o mesmo CLI (`--slice`, `--export-3mf`). Saída: .gcode.3mf.
- **prusa**: 3MF com `Metadata/Slic3r_PE_model.config` (um volume por slot, cada um no seu
  extrusor) e os perfis `.ini` exportados pelo usuário. Saída: .gcode.
- **cura**: CuraEngine com um STL por slot, cada um no seu extrusor, a definição da
  impressora em JSON e os ajustes em `-s chave=valor`. Saída: .gcode.

Prusa e Cura não sabem falar com o AMS: peça multicor numa impressora Bambu é recusada
com a orientação de usar Bambu Studio ou Orca. Nenhum caminho aqui imprime ou fala com
impressora. Stdlib pura.
"""

import os
import shutil
from pathlib import Path

NOMES = ("bambu", "orca", "prusa", "cura")
NATIVOS = ("bambu", "orca")  # projeto 3MF nativo e perfis BBL

# (nome no PATH, pasta em Program Files/LOCALAPPDATA, executável)
_PROCURA = {
    "orca": ("orca-slicer", ("OrcaSlicer",), "orca-slicer.exe"),
    "prusa": ("prusa-slicer-console", ("Prusa3D/PrusaSlicer", "PrusaSlicer"),
              "prusa-slicer-console.exe"),
    "cura": ("CuraEngine", ("UltiMaker Cura", "Ultimaker Cura"), "CuraEngine.exe"),
}


def nome(config):
    escolhido = ((config.get("slicer") or {}).get("nome") or "bambu").lower()
    if escolhido not in NOMES:
        raise ValueError(f"slicer.nome desconhecido: {escolhido!r}; use {', '.join(NOMES)}")
    return escolhido


def _pastas_base():
    return [Path(b) for b in (os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA"))
            if b]


def achar(nome_slicer, config, procurar=shutil.which, pastas=None):
    """{"exe", "origem"} do fatiador. Configuração → PATH → pastas padrão."""
    configurado = (config.get("slicer") or {}).get("exe")
    if configurado:
        if Path(configurado).is_file():
            return {"exe": configurado, "origem": "config"}
        return {"exe": None, "origem": None, "erro": f"slicer.exe não existe: {configurado}"}
    no_path, subpastas, arquivo = _PROCURA[nome_slicer]
    achado = procurar(no_path)
    if achado:
        return {"exe": achado, "origem": "path"}
    for base in pastas if pastas is not None else _pastas_base():
        for sub in ("", "Programs"):
            for pasta in subpastas:
                # Cura instala com a versão no nome da pasta: "UltiMaker Cura 5.8.1".
                for candidata in sorted(Path(base, sub).glob(pasta + "*"), reverse=True):
                    exe = candidata / arquivo
                    if exe.is_file():
                        return {"exe": str(exe), "origem": "padrao"}
    return {"exe": None, "origem": None}


def instalados(config):
    """{nome: caminho ou None} dos fatiadores além do Bambu Studio."""
    return {n: achar(n, {"slicer": {}} if n != nome(config) else config)["exe"]
            for n in _PROCURA}
