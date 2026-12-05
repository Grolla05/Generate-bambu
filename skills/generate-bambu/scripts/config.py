"""Configuração local da skill, guardada fora da pasta dela.

Atualizar o plugin troca a pasta da skill inteira: por isso tudo vive em
~/.generate-bambu/ (ou no arquivo de GENERATE_BAMBU_CONFIG). O access code da
impressora fica à parte, para que ler ou mostrar a configuração nunca exponha o
código: no cofre do sistema (Credential Manager do Windows) quando a biblioteca
`keyring` está instalada, senão em segredos.json. BAMBU_ACCESS_CODE vence os dois.

    python config.py mostrar
    python config.py definir bambu_studio.exe "D:/Bambu Studio/bambu-studio.exe"
    python config.py maquina "A1 mini"
    python config.py definir maquina.mesa_mm 220 --forcar   # só para máquina personalizada
    python config.py codigo        # rode você mesmo: pede o access code sem ecoar

O contexto de quem usa (negócio, licenças, onde registrar) fica em perfil.md, na mesma
pasta, e nunca no repositório.

Stdlib pura; `keyring` é opcional.
"""

import argparse
import copy
import getpass
import json
import os
import re
import sys
from pathlib import Path

try:  # Opcional: sem ela o código fica em segredos.json, como antes.
    import keyring
except ImportError:
    keyring = None

COFRE_SERVICO, COFRE_USUARIO = "generate-bambu", "access_code"

# Só a A1 imprimiu de verdade (`impressao_testada`). A1 mini e P1S foram conferidas até
# o fatiamento; P1P, X1C e P2S só têm os nomes de perfil conferidos no repositório do
# Bambu Studio. "A1 sem AMS" é a A1 com o carretel externo: um slot só.
MAQUINA_TESTADA = "A1"
MAQUINAS = {
    "A1": {
        "mesa_mm": 256, "limite_mm": 250, "slots": 4,
        "impressora": "Bambu Lab A1 0.4 nozzle",
        "processo": "0.12mm Fine @BBL A1",
        "filamento_padrao": "Bambu PLA Basic @BBL A1",
        "impressao_testada": True,
        "filamentos": {
            "PLA": "Bambu PLA Basic @BBL A1",
            "PLA Matte": "Bambu PLA Matte @BBL A1",
            "PLA Silk": "Bambu PLA Silk+ @BBL A1",
            "PETG": "Bambu PETG HF @BBL A1",
            "TPU": "Bambu TPU 95A HF @BBL A1",
        },
    },
    "A1 sem AMS": {
        "mesa_mm": 256, "limite_mm": 250, "slots": 1,
        "impressora": "Bambu Lab A1 0.4 nozzle",
        "processo": "0.12mm Fine @BBL A1",
        "filamento_padrao": "Bambu PLA Basic @BBL A1",
        "impressao_testada": False,
        "filamentos": {
            "PLA": "Bambu PLA Basic @BBL A1",
            "PLA Matte": "Bambu PLA Matte @BBL A1",
            "PLA Silk": "Bambu PLA Silk+ @BBL A1",
            "PETG": "Bambu PETG HF @BBL A1",
            "TPU": "Bambu TPU 95A HF @BBL A1",
        },
    },
    "A1 mini": {
        "mesa_mm": 180, "limite_mm": 175, "slots": 4,
        "impressora": "Bambu Lab A1 mini 0.4 nozzle",
        "processo": "0.12mm Fine @BBL A1M",
        "filamento_padrao": "Bambu PLA Basic @BBL A1M",
        "impressao_testada": False,
        "filamentos": {
            "PLA": "Bambu PLA Basic @BBL A1M",
            "PLA Matte": "Bambu PLA Matte @BBL A1M",
            "PLA Silk": "Bambu PLA Silk+ @BBL A1M",
            "PETG": "Bambu PETG HF @BBL A1M",
            "TPU": "Bambu TPU 95A HF @BBL A1M",
        },
    },
    "P1S": {
        "mesa_mm": 256, "limite_mm": 250, "slots": 4,
        "impressora": "Bambu Lab P1S 0.4 nozzle",
        "processo": "0.12mm Fine @BBL P1P",
        "filamento_padrao": "Bambu PLA Basic @BBL P1S 0.4 nozzle",
        "impressao_testada": False,
        "filamentos": {
            "PLA": "Bambu PLA Basic @BBL P1S 0.4 nozzle",
            "PLA Matte": "Bambu PLA Matte @BBL P1S 0.4 nozzle",
            "PLA Silk": "Bambu PLA Silk+ @BBL P1S 0.4 nozzle",
            "PETG": "Bambu PETG HF @BBL P1S 0.4 nozzle",
            "TPU": "Bambu TPU 95A HF @BBL P1S",
        },
    },
    "P1P": {
        "mesa_mm": 256, "limite_mm": 250, "slots": 4,
        "impressora": "Bambu Lab P1P 0.4 nozzle",
        "processo": "0.12mm Fine @BBL P1P",
        "filamento_padrao": "Bambu PLA Basic @BBL P1P",
        "impressao_testada": False,
        "filamentos": {
            "PLA": "Bambu PLA Basic @BBL P1P",
            "PLA Matte": "Bambu PLA Matte @BBL P1P",
            "PLA Silk": "Bambu PLA Silk+ @BBL P1P",
            "PETG": "Bambu PETG HF @BBL P1P 0.4 nozzle",
            "TPU": "Bambu TPU 95A HF @BBL P1P",
        },
    },
    "X1C": {
        "mesa_mm": 256, "limite_mm": 250, "slots": 4,
        "impressora": "Bambu Lab X1 Carbon 0.4 nozzle",
        "processo": "0.12mm Fine @BBL X1C",
        "filamento_padrao": "Bambu PLA Basic @BBL X1C",
        "impressao_testada": False,
        "filamentos": {
            "PLA": "Bambu PLA Basic @BBL X1C",
            "PLA Matte": "Bambu PLA Matte @BBL X1C",
            "PLA Silk": "Bambu PLA Silk+ @BBL X1C",
            "PETG": "Bambu PETG HF @BBL X1C",
            "TPU": "Bambu TPU 95A HF @BBL X1C",
        },
    },
    "P2S": {
        "mesa_mm": 256, "limite_mm": 250, "slots": 4,
        "impressora": "Bambu Lab P2S 0.4 nozzle",
        "processo": "0.12mm High Quality @BBL P2S",
        "filamento_padrao": "Bambu PLA Basic @BBL P2S",
        "impressao_testada": False,
        "filamentos": {
            "PLA": "Bambu PLA Basic @BBL P2S",
            "PLA Matte": "Bambu PLA Matte @BBL P2S",
            "PLA Silk": "Bambu PLA Silk+ @BBL P2S",
            "PETG": "Bambu PETG HF @BBL P2S 0.4 nozzle",
            "TPU": "Bambu TPU 95A HF @BBL P2S",
        },
    },
}
_CAMPOS_MAQUINA = ("mesa_mm", "limite_mm", "slots")
_CAMPOS_PERFIS = ("impressora", "processo", "filamento_padrao")

PADRAO = {
    "versao": 1,
    "pasta_saida": None,
    "fusion": {"projeto": "generate-bambu", "url_mcp": "http://127.0.0.1:27182/mcp"},
    "maquina": {"modelo": "A1", "mesa_mm": 256, "limite_mm": 250, "slots": 4},
    "bambu_studio": {
        "exe": None,
        "impressora": "Bambu Lab A1 0.4 nozzle",
        "processo": "0.12mm Fine @BBL A1",
        "filamento_padrao": "Bambu PLA Basic @BBL A1",
        "mesa": "Textured PEI Plate",
        # Material → perfil de filamento, por cima do preset da máquina (F4).
        "filamentos": {},
    },
    "impressora": {"host": None, "serial": None},
    # Telegram do status --acompanhar --notificar; o token fica na variável de ambiente.
    "notificacao": {"telegram_chat_id": None},
    # Fatiador: bambu (padrão), orca, prusa ou cura. Ver scripts/slicers/__init__.py.
    "slicer": {"nome": "bambu", "exe": None, "perfis": [], "definicao": None,
               "ajustes": {}, "camada_mm": 0.12},
    "modelador": {"preferido": None, "blender_exe": None},
    "registro": {"prefixo_id": "A", "nota": None, "secao": None},
}


class ErroConfig(ValueError):
    """config.json ou segredos.json ilegível: a mensagem diz qual arquivo e o que fazer."""


def caminho_config():
    env = os.environ.get("GENERATE_BAMBU_CONFIG")
    return Path(env) if env else Path.home() / ".generate-bambu" / "config.json"


def caminho_segredos(config=None):
    return (config or caminho_config()).with_name("segredos.json")


def caminho_perfil(config=None):
    return (config or caminho_config()).with_name("perfil.md")


def _mesclar(base, novo):
    for chave, valor in novo.items():
        if isinstance(valor, dict) and isinstance(base.get(chave), dict):
            _mesclar(base[chave], valor)
        else:
            base[chave] = valor
    return base


def _ler_json(caminho):
    """Objeto JSON do arquivo, ou ErroConfig dizendo qual arquivo corrigir."""
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise ErroConfig(
            f"{caminho.name} inválido em {caminho}: {erro} — corrija ou apague o arquivo"
        ) from erro
    if not isinstance(dados, dict):
        raise ErroConfig(
            f"{caminho.name} inválido em {caminho}: precisa ser um objeto JSON "
            f"({{...}}), veio {type(dados).__name__} — corrija ou apague o arquivo"
        )
    return dados


def _gravar(caminho, dados):
    """Grava num .tmp ao lado e troca de uma vez: queda no meio não deixa arquivo cortado."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_name(caminho.name + ".tmp")
    try:
        with temporario.open("w", encoding="utf-8") as saida:
            saida.write(json.dumps(dados, ensure_ascii=False, indent=2) + "\n")
            saida.flush()
            os.fsync(saida.fileno())
        os.replace(temporario, caminho)
    finally:
        temporario.unlink(missing_ok=True)


gravar_json = _gravar


def carregar(caminho=None):
    """Padrões sobrepostos pelo arquivo. Chave nova da skill aparece sem migrar nada."""
    caminho = caminho or caminho_config()
    config = copy.deepcopy(PADRAO)
    if caminho.is_file():
        _mesclar(config, _ler_json(caminho))
    return config


def _chave_de_maquina(chave):
    grupo, _, final = chave.partition(".")
    return grupo == "maquina" or (grupo == "bambu_studio" and final in ("impressora", "processo"))


def definir(chave, valor, caminho=None, *, forcar=False):
    """Grava uma chave pontuada (`bambu_studio.exe`), recusando o que não existe no padrão.

    Mesa, limites e perfis de impressora/processo andam juntos: trocar um só fatiaria na
    mesa errada. Essas chaves só mudam por `escolher_maquina`, ou com `forcar` para uma
    máquina personalizada, que então deixa de se passar pelo preset.
    """
    if chave == "versao":
        raise ValueError("versao é interna da skill e não se define à mão")
    if _chave_de_maquina(chave) and not forcar:
        raise ValueError(
            f"{chave} muda junto com a mesa e os perfis: use `config.py maquina <nome>` "
            f"({', '.join(MAQUINAS)}), ou `definir --forcar` para máquina personalizada"
        )
    caminho = caminho or caminho_config()
    config = carregar(caminho)
    alvo, modelo = config, PADRAO
    *grupos, final = chave.split(".")
    for grupo in grupos:
        if not isinstance(modelo.get(grupo), dict):
            raise ValueError(f"chave desconhecida: {chave}")
        alvo, modelo = alvo[grupo], modelo[grupo]
    if final not in modelo or isinstance(modelo[final], dict):
        raise ValueError(f"chave desconhecida: {chave}")
    if isinstance(modelo[final], int):
        try:
            valor = int(valor)
        except (TypeError, ValueError) as erro:
            raise ValueError(f"{chave} precisa ser número: {valor}") from erro
    alvo[final] = valor
    if _chave_de_maquina(chave) and chave != "maquina.modelo":
        config["maquina"]["modelo"] = "personalizada"
    _gravar(caminho, config)
    return config


def escolher_maquina(nome, caminho=None):
    """Grava limites e perfis juntos: um sem o outro fatiaria na mesa errada."""
    if nome not in MAQUINAS:
        raise ValueError(f"máquina desconhecida: {nome}; use {', '.join(MAQUINAS)}")
    caminho = caminho or caminho_config()
    config = carregar(caminho)
    preset = MAQUINAS[nome]
    config["maquina"] = {"modelo": nome, **{k: preset[k] for k in _CAMPOS_MAQUINA}}
    config["bambu_studio"].update({k: preset[k] for k in _CAMPOS_PERFIS})
    _gravar(caminho, config)
    return config


def filamentos(config):
    """{material: perfil} do preset da máquina, com o que o usuário pôs por cima."""
    preset = MAQUINAS.get(config["maquina"].get("modelo"), {}).get("filamentos", {})
    return {**preset, **(config["bambu_studio"].get("filamentos") or {})}


def perfil_do_material(material, config):
    """Perfil de filamento de um material (PLA, PETG...) ou o próprio nome se já é perfil."""
    if "@" in material:
        return material
    tabela = filamentos(config)
    for nome, perfil_ in tabela.items():
        if nome.casefold() == material.strip().casefold():
            return perfil_
    raise ValueError(
        f"material desconhecido: {material!r}; use {', '.join(tabela) or 'um nome de perfil'}"
        " ou o nome completo do perfil (com @BBL)"
    )


def limites_maquina(caminho=None):
    """(limite_mm, slots, aviso) da máquina configurada.

    Config ilegível ou sem os campos não trava quem só quer validar: volta aos limites
    da A1 e devolve em `aviso` o motivo. Sem problema, `aviso` é None.
    """
    padrao = PADRAO["maquina"]
    try:
        maquina = carregar(caminho)["maquina"]
        return maquina["limite_mm"], maquina["slots"], None
    except (ValueError, OSError) as erro:
        motivo = str(erro)
    except (KeyError, TypeError):
        motivo = "seção maquina sem limite_mm/slots"
    return padrao["limite_mm"], padrao["slots"], (
        f"usei os limites padrão ({padrao['modelo']}: {padrao['limite_mm']} mm, "
        f"{padrao['slots']} slots) porque o config não deu: {motivo}"
    )


def _ler_cofre():
    if keyring is None:
        return None
    try:
        return keyring.get_password(COFRE_SERVICO, COFRE_USUARIO)
    except Exception:  # backend ausente ou travado: cai no arquivo
        return None


def _gravar_cofre(codigo):
    if keyring is None:
        return False
    try:
        keyring.set_password(COFRE_SERVICO, COFRE_USUARIO, codigo)
    except Exception:  # sem backend usável: grava no arquivo
        return False
    return True


def origem_access_code(caminho=None):
    """(origem, código): origem é "ambiente", "cofre", "arquivo" ou None."""
    env = os.environ.get("BAMBU_ACCESS_CODE")
    if env:
        return "ambiente", env
    cofre = _ler_cofre()
    if cofre:
        return "cofre", cofre
    arquivo = caminho_segredos(caminho)
    codigo = _ler_json(arquivo).get("access_code") if arquivo.is_file() else None
    return ("arquivo", codigo) if codigo else (None, None)


def access_code(caminho=None):
    return origem_access_code(caminho)[1]


def validar_access_code(codigo):
    """O access code da Bambu tem 8 letras ou números (tela da impressora)."""
    codigo = (codigo or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9]{8}", codigo):
        raise ValueError(
            "access code inválido: são 8 letras ou números, como aparece na tela da impressora"
        )
    return codigo


def gravar_access_code(codigo, caminho=None):
    """Grava no cofre do sistema se der, senão em segredos.json. Devolve a origem usada.

    Indo para o cofre, o código antigo sai de segredos.json para não ficar em texto puro.
    """
    codigo = validar_access_code(codigo)
    arquivo = caminho_segredos(caminho)
    if _gravar_cofre(codigo):
        if arquivo.is_file():
            segredos = _ler_json(arquivo)
            if segredos.pop("access_code", None) is not None:
                if segredos:
                    _gravar(arquivo, segredos)
                else:
                    arquivo.unlink()
        return "cofre"
    _gravar(arquivo, {"access_code": codigo})
    return "arquivo"


def perfil(caminho=None):
    arquivo = caminho_perfil(caminho)
    return {"caminho": str(arquivo), "existe": arquivo.is_file()}


def mostrar(caminho=None):
    origem, codigo = origem_access_code(caminho)
    return {
        "arquivo": str(caminho or caminho_config()),
        "config": carregar(caminho),
        "perfil": perfil(caminho),
        "access_code_definido": bool(codigo),
        "access_code_origem": origem,
    }


def imprimir_json(dados):
    """Saída dos scripts para o agente: JSON em UTF-8, mesmo em console cp1252."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(dados, ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    comandos = parser.add_subparsers(dest="comando", required=True)
    comandos.add_parser("mostrar")
    comandos.add_parser("codigo")
    p_definir = comandos.add_parser("definir")
    p_definir.add_argument("chave")
    p_definir.add_argument("valor")
    p_definir.add_argument("--forcar", action="store_true",
                           help="libera mesa, limites e perfis para máquina personalizada")
    p_maquina = comandos.add_parser("maquina")
    p_maquina.add_argument("nome")
    args = parser.parse_args(argv)

    try:
        if args.comando == "definir":
            definir(args.chave, args.valor, forcar=args.forcar)
        elif args.comando == "maquina":
            escolher_maquina(args.nome)
    except ValueError as erro:
        print(erro, file=sys.stderr)
        return 2
    if args.comando == "codigo":
        try:
            destino = gravar_access_code(getpass.getpass("Access code da impressora: "))
        except ValueError as erro:
            print(erro, file=sys.stderr)
            return 2
        if destino == "cofre":
            print("Gravado no cofre de credenciais do sistema (keyring).")
        else:
            print(f"Gravado em {caminho_segredos()}"
                  " (instale `keyring` para guardar no cofre do sistema)")
        return 0
    try:
        dados = mostrar()
    except ValueError as erro:
        imprimir_json({"erro": str(erro)})
        return 2
    imprimir_json(dados)
    return 0


if __name__ == "__main__":
    sys.exit(main())
