"""Passo 0: o que está pronto nesta máquina, em JSON para o agente decidir.

Testa o MCP do Fusion com um `initialize` de verdade, porque porta aberta não prova
que o servidor certo responde, e procura o Bambu Studio, que pode ter sido instalado
fora do caminho padrão (o instalador deixa escolher a pasta).

    python diagnostico.py

Stdlib pura.
"""

import copy
import json
import os
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

import config as cfg
import perfis
import slicers

TIMEOUT_S = 2.0
_INICIALIZAR = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "generate-bambu-diagnostico", "version": "1"},
    },
}
INSTRUCOES = {
    "respondendo": "",
    "porta_fechada": (
        "Fusion fechado ou servidor desligado: abra o Fusion e ligue Preferences → General → "
        "API → Fusion MCP Server, com Apply e depois OK."
    ),
    "sem_mcp": (
        "Algo responde nessa porta, mas não é o MCP do Fusion: confira fusion.url_mcp e o que "
        "está usando a porta."
    ),
}


def _json_da_resposta(corpo):
    """A resposta vem como JSON puro ou como evento SSE (`data: {...}`)."""
    texto = corpo.decode("utf-8", "replace").strip()
    if not texto.startswith("{"):
        linhas = [li[5:].strip() for li in texto.splitlines() if li.startswith("data:")]
        texto = linhas[0] if linhas else ""
    try:
        dados = json.loads(texto)
    except ValueError:
        return None
    return dados if isinstance(dados, dict) else None


def testar_mcp(url, timeout=TIMEOUT_S):
    pedido = urllib.request.Request(
        url,
        data=json.dumps(_INICIALIZAR).encode(),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    # Proxy do sistema não pode interceptar 127.0.0.1.
    abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
    try:
        with abrir(pedido, timeout=timeout) as resposta:
            dados = _json_da_resposta(resposta.read())
    except urllib.error.HTTPError as erro:
        return {"estado": "sem_mcp", "detalhe": f"HTTP {erro.code}"}
    except (urllib.error.URLError, OSError) as erro:
        motivo = getattr(erro, "reason", erro)
        return {"estado": "porta_fechada", "detalhe": str(motivo)}
    resultado = (dados or {}).get("result")
    if not isinstance(resultado, dict) or "serverInfo" not in resultado:
        return {"estado": "sem_mcp", "detalhe": "resposta não é um initialize de MCP"}
    return {"estado": "respondendo", "servidor": resultado["serverInfo"]}


def versao_do_exe(exe):
    """Versão gravada no próprio exe (FileVersion), como `02.09.01.70`; None se não der.

    Fora do Windows, ou em arquivo sem recurso de versão, devolve None: quem chama avisa
    que a versão é desconhecida em vez de supor a testada.
    """
    try:
        import ctypes
        from ctypes import wintypes
        versao = ctypes.WinDLL("version")
    except (ImportError, AttributeError, OSError):
        return None
    caminho = str(exe)
    tamanho = versao.GetFileVersionInfoSizeW(caminho, None)
    if not tamanho:
        return None
    dados = ctypes.create_string_buffer(tamanho)
    if not versao.GetFileVersionInfoW(caminho, 0, tamanho, dados):
        return None
    info, comprimento = ctypes.c_void_p(), wintypes.UINT()
    if not versao.VerQueryValueW(dados, "\\", ctypes.byref(info), ctypes.byref(comprimento)):
        return None
    if comprimento.value < 52 or not info.value:
        return None
    # VS_FIXEDFILEINFO: assinatura, versão da estrutura, FileVersionMS, FileVersionLS...
    campos = (wintypes.DWORD * 4).from_address(info.value)
    if campos[0] != 0xFEEF04BD:
        return None
    alta, baixa = campos[2], campos[3]
    return f"{alta >> 16:02d}.{alta & 0xFFFF:02d}.{baixa >> 16:02d}.{baixa & 0xFFFF:02d}"


def _bambu_no_registro():
    """(exe, versão) da instalação registrada no Windows; o exe vem do DisplayIcon."""
    try:
        import winreg
    except ImportError:
        return None, None
    raizes = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE,
         r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for raiz, caminho in raizes:
        try:
            pai = winreg.OpenKey(raiz, caminho)
        except OSError:
            continue
        with pai:
            for i in range(winreg.QueryInfoKey(pai)[0]):
                try:
                    with winreg.OpenKey(pai, winreg.EnumKey(pai, i)) as chave:
                        if winreg.QueryValueEx(chave, "DisplayName")[0] != "Bambu Studio":
                            continue
                        icone = winreg.QueryValueEx(chave, "DisplayIcon")[0]
                        versao = winreg.QueryValueEx(chave, "DisplayVersion")[0]
                except OSError:
                    continue
                return icone.split(",")[0].strip('"'), versao
    return None, None


def achar_bambu_studio(config, registro=_bambu_no_registro, versao_de=None):
    """Ordem: configuração → PATH → registro → pastas padrão. Devolve o que achou e de onde.

    A versão vem do registro do Windows ou, sem ela, do próprio exe.
    """
    versao_de = versao_de or versao_do_exe

    def achado(exe, origem, versao=None):
        return {"exe": exe, "versao": versao or versao_de(exe), "origem": origem}

    configurado = config["bambu_studio"]["exe"]
    if configurado:
        if Path(configurado).is_file():
            return achado(configurado, "config")
        return {"exe": None, "versao": None, "origem": None,
                "erro": f"bambu_studio.exe não existe: {configurado}"}
    no_path = shutil.which("bambu-studio")
    if no_path:
        return achado(no_path, "path")
    exe, versao = registro()
    if exe and Path(exe).is_file():
        return achado(exe, "registro", versao)
    for base in filter(None, (os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA"))):
        for sub in ("", "Programs"):
            padrao = Path(base, sub, "Bambu Studio", "bambu-studio.exe")
            if padrao.is_file():
                return achado(str(padrao), "padrao")
    return {"exe": None, "versao": None, "origem": None}


def diagnosticar(config, testar=None, achar=achar_bambu_studio):
    fusion = (testar or testar_mcp)(config["fusion"]["url_mcp"])
    fusion["instrucao"] = INSTRUCOES[fusion["estado"]]
    bambu = achar(config)
    bambu["versao_testada"] = bambu.get("versao") == perfis.VERSAO_TESTADA
    bambu["testada_na"] = perfis.VERSAO_TESTADA
    pasta = config["pasta_saida"]
    modelo = config["maquina"]["modelo"]
    return {
        "fusion": fusion,
        "bambu_studio": bambu,
        "slicer": (config.get("slicer") or {}).get("nome") or "bambu",
        "outros_slicers": slicers.instalados(config),
        "python": ".".join(map(str, sys.version_info[:3])),
        "pasta_saida": {"caminho": pasta, "existe": bool(pasta) and Path(pasta).is_dir()},
        "perfil": cfg.perfil(),
        "maquina": config["maquina"],
        "impressao_testada": bool(cfg.MAQUINAS.get(modelo, {}).get("impressao_testada")),
        "fatiar_por_cli": bool(bambu["exe"]),
    }


def main():
    # Config ilegível vira um item do diagnóstico, que segue com os padrões.
    try:
        config, erro = cfg.carregar(), None
    except ValueError as falha:
        config, erro = copy.deepcopy(cfg.PADRAO), str(falha)
    cfg.imprimir_json({"config": {"erro": erro}, **diagnosticar(config)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
