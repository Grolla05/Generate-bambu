"""Testa a configuração local da skill, sempre em pasta temporária."""

import json
import subprocess

import config as cfg
import pytest
from conftest import RAIZ, SKILL


@pytest.fixture(autouse=True)
def sem_ambiente(monkeypatch):
    monkeypatch.delenv("GENERATE_BAMBU_CONFIG", raising=False)
    monkeypatch.delenv("BAMBU_ACCESS_CODE", raising=False)


def test_exemplo_versionado_e_igual_ao_padrao():
    exemplo = json.loads((SKILL / "config.example.json").read_text(encoding="utf-8"))

    assert exemplo == cfg.PADRAO


def test_sem_arquivo_devolve_padroes(tmp_path):
    assert cfg.carregar(tmp_path / "config.json") == cfg.PADRAO


def test_arquivo_sobrepoe_sem_perder_chaves_novas(tmp_path):
    arquivo = tmp_path / "config.json"
    arquivo.write_text('{"bambu_studio": {"exe": "x.exe"}}', encoding="utf-8")

    config = cfg.carregar(arquivo)

    assert config["bambu_studio"]["exe"] == "x.exe"
    assert config["bambu_studio"]["processo"] == cfg.PADRAO["bambu_studio"]["processo"]


def test_ambiente_escolhe_o_arquivo(tmp_path, monkeypatch):
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(tmp_path / "outro.json"))

    assert cfg.caminho_config() == tmp_path / "outro.json"


def test_definir_grava_chave_pontuada(tmp_path):
    arquivo = tmp_path / "pasta" / "config.json"

    cfg.definir("impressora.host", "192.0.2.10", arquivo)

    assert cfg.carregar(arquivo)["impressora"]["host"] == "192.0.2.10"


@pytest.mark.parametrize("chave", ["nada", "impressora.nada", "impressora", "versao.x"])
def test_definir_recusa_chave_desconhecida(tmp_path, chave):
    with pytest.raises(ValueError, match="desconhecida"):
        cfg.definir(chave, "x", tmp_path / "config.json")


def test_definir_converte_numero(tmp_path):
    arquivo = tmp_path / "config.json"

    cfg.definir("maquina.slots", "2", arquivo, forcar=True)

    assert cfg.carregar(arquivo)["maquina"]["slots"] == 2


def test_definir_recusa_texto_em_campo_numerico(tmp_path):
    with pytest.raises(ValueError, match="número"):
        cfg.definir("maquina.slots", "muitos", tmp_path / "config.json", forcar=True)


@pytest.mark.parametrize("chave", [
    "maquina.mesa_mm", "maquina.limite_mm", "maquina.slots", "maquina.modelo",
    "bambu_studio.impressora", "bambu_studio.processo",
])
def test_definir_recusa_chave_de_maquina_sem_forcar(tmp_path, chave):
    arquivo = tmp_path / "config.json"

    with pytest.raises(ValueError, match="config.py maquina"):
        cfg.definir(chave, "180", arquivo)

    assert not arquivo.exists()


def test_definir_forcado_marca_maquina_personalizada(tmp_path):
    arquivo = tmp_path / "config.json"

    cfg.definir("maquina.mesa_mm", "220", arquivo, forcar=True)

    maquina = cfg.carregar(arquivo)["maquina"]
    assert maquina["mesa_mm"] == 220
    assert maquina["modelo"] == "personalizada"


def test_definir_forcado_aceita_nome_da_maquina(tmp_path):
    arquivo = tmp_path / "config.json"
    cfg.definir("bambu_studio.processo", "0.20mm Standard @BBL A1", arquivo, forcar=True)

    cfg.definir("maquina.modelo", "Minha A1", arquivo, forcar=True)

    assert cfg.carregar(arquivo)["maquina"]["modelo"] == "Minha A1"


@pytest.mark.parametrize("chave", ["bambu_studio.filamento_padrao", "bambu_studio.mesa"])
def test_definir_filamento_e_mesa_continuam_livres(tmp_path, chave):
    arquivo = tmp_path / "config.json"

    cfg.definir(chave, "x", arquivo)

    assert cfg.carregar(arquivo)["maquina"]["modelo"] == "A1"


def test_definir_recusa_versao(tmp_path):
    with pytest.raises(ValueError, match="interna"):
        cfg.definir("versao", "2", tmp_path / "config.json", forcar=True)


def test_cli_definir_maquina_sem_forcar_sai_com_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(tmp_path / "config.json"))

    assert cfg.main(["definir", "maquina.mesa_mm", "180"]) == 2
    assert "config.py maquina" in capsys.readouterr().err
    assert cfg.main(["definir", "maquina.mesa_mm", "180", "--forcar"]) == 0


@pytest.mark.parametrize("nome", list(cfg.MAQUINAS))
def test_maquina_grava_limites_e_perfis_juntos(tmp_path, nome):
    arquivo = tmp_path / "config.json"
    cfg.definir("bambu_studio.exe", "x.exe", arquivo)

    cfg.escolher_maquina(nome, arquivo)

    config = cfg.carregar(arquivo)
    preset = cfg.MAQUINAS[nome]
    assert config["maquina"]["modelo"] == nome
    assert config["maquina"]["limite_mm"] == preset["limite_mm"]
    assert config["bambu_studio"]["processo"] == preset["processo"]
    assert config["bambu_studio"]["exe"] == "x.exe"


def test_limites_maquina_sem_arquivo_usa_a1(tmp_path):
    assert cfg.limites_maquina(tmp_path / "config.json") == (250, 4, None)


def test_limites_maquina_seguem_a_maquina_escolhida(tmp_path):
    arquivo = tmp_path / "config.json"
    cfg.escolher_maquina("A1 mini", arquivo)

    assert cfg.limites_maquina(arquivo) == (175, 4, None)


@pytest.mark.parametrize("conteudo", ["{ruim", '{"maquina": "A1 mini"}'])
def test_limites_maquina_com_config_ruim_volta_ao_padrao_e_avisa(tmp_path, conteudo):
    arquivo = tmp_path / "config.json"
    arquivo.write_text(conteudo, encoding="utf-8")

    limite, slots, aviso = cfg.limites_maquina(arquivo)

    assert (limite, slots) == (250, 4)
    assert aviso and "padrão" in aviso


def test_maquina_recusa_nome_desconhecido(tmp_path):
    with pytest.raises(ValueError, match="desconhecida"):
        cfg.escolher_maquina("Ender 3", tmp_path / "config.json")


def test_padrao_e_o_preset_da_a1():
    preset = cfg.MAQUINAS[cfg.PADRAO["maquina"]["modelo"]]

    assert cfg.PADRAO["maquina"]["limite_mm"] == preset["limite_mm"]
    assert cfg.PADRAO["bambu_studio"]["processo"] == preset["processo"]


def test_perfil_fica_ao_lado_da_config(tmp_path):
    arquivo = tmp_path / "config.json"

    assert cfg.perfil(arquivo) == {"caminho": str(tmp_path / "perfil.md"), "existe": False}

    (tmp_path / "perfil.md").write_text("x", encoding="utf-8")

    assert cfg.perfil(arquivo)["existe"] is True
    assert cfg.mostrar(arquivo)["perfil"]["existe"] is True


def test_comando_maquina(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(tmp_path / "config.json"))

    assert cfg.main(["maquina", "P1S"]) == 0
    assert cfg.main(["maquina", "Ender 3"]) == 2
    capsys.readouterr()

    assert cfg.carregar()["maquina"]["modelo"] == "P1S"


def test_access_code_fica_fora_da_config(tmp_path):
    arquivo = tmp_path / "config.json"
    cfg.definir("impressora.serial", "ABC", arquivo)

    cfg.gravar_access_code("fixture-codigo", arquivo)

    assert "fixture-codigo" not in arquivo.read_text(encoding="utf-8")
    assert "fixture-codigo" not in json.dumps(cfg.mostrar(arquivo))
    assert cfg.mostrar(arquivo)["access_code_definido"] is True
    assert cfg.access_code(arquivo) == "fixture-codigo"


def test_access_code_do_ambiente_vence(tmp_path, monkeypatch):
    arquivo = tmp_path / "config.json"
    cfg.gravar_access_code("do-arquivo", arquivo)
    monkeypatch.setenv("BAMBU_ACCESS_CODE", "do-ambiente")

    assert cfg.access_code(arquivo) == "do-ambiente"


def test_config_com_bom_e_lida(tmp_path):
    arquivo = tmp_path / "config.json"
    arquivo.write_bytes(b'\xef\xbb\xbf{"pasta_saida": "D:/x"}')

    assert cfg.carregar(arquivo)["pasta_saida"] == "D:/x"


def test_comando_codigo_nao_ecoa(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setattr(cfg.getpass, "getpass", lambda _: " fixture-codigo ")

    assert cfg.main(["codigo"]) == 0

    assert "fixture-codigo" not in capsys.readouterr().out
    assert cfg.access_code() == "fixture-codigo"


def test_nenhum_segredo_ou_config_local_versionado():
    arquivos = subprocess.run(
        ["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True
    ).stdout.splitlines()

    nomes = {a.rsplit("/", 1)[-1] for a in arquivos}
    assert not nomes & {"config.json", "segredos.json", "config.local.json"}
