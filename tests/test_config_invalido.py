"""Config ou segredos corrompidos: todo script devolve JSON de erro, nunca traceback (B2/M3)."""

import json

import agrupar
import config as cfg
import detectar_modeladores as dm
import diagnostico as dg
import fatiar as ft
import pytest
import registro as rg
import status as st

INVALIDOS = ["{ruim", "[]", '"texto"']


@pytest.fixture
def arquivo(tmp_path, monkeypatch):
    caminho = tmp_path / "config.json"
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(caminho))
    monkeypatch.delenv("BAMBU_ACCESS_CODE", raising=False)
    return caminho


@pytest.mark.parametrize("conteudo", INVALIDOS)
def test_carregar_recusa_config_invalido(arquivo, conteudo):
    arquivo.write_text(conteudo, encoding="utf-8")

    with pytest.raises(cfg.ErroConfig) as erro:
        cfg.carregar()

    assert str(arquivo) in str(erro.value)
    assert "corrija ou apague" in str(erro.value)


def test_erro_config_e_value_error():
    assert issubclass(cfg.ErroConfig, ValueError)


@pytest.mark.parametrize("conteudo", INVALIDOS)
def test_access_code_recusa_segredos_invalido(arquivo, conteudo):
    cfg.caminho_segredos().write_text(conteudo, encoding="utf-8")

    with pytest.raises(cfg.ErroConfig):
        cfg.access_code()


def test_definir_nao_sobrescreve_config_invalido(arquivo):
    arquivo.write_text("{ruim", encoding="utf-8")

    with pytest.raises(cfg.ErroConfig):
        cfg.definir("pasta_saida", "D:/saida")

    assert arquivo.read_text(encoding="utf-8") == "{ruim"


def test_gravar_nao_deixa_temporario(arquivo):
    cfg.definir("pasta_saida", "D:/saida")

    assert cfg.carregar()["pasta_saida"] == "D:/saida"
    assert [p.name for p in arquivo.parent.iterdir()] == ["config.json"]


def test_gravar_preserva_o_antigo_se_a_troca_falhar(arquivo, monkeypatch):
    cfg.definir("pasta_saida", "D:/antiga")

    def falhar(*_):
        raise OSError("disco cheio")

    monkeypatch.setattr(cfg.os, "replace", falhar)
    with pytest.raises(OSError):
        cfg.definir("pasta_saida", "D:/nova")

    assert cfg.carregar()["pasta_saida"] == "D:/antiga"
    assert [p.name for p in arquivo.parent.iterdir()] == ["config.json"]


MAINS = {
    "fatiar": lambda pasta: ft.main([str(pasta / "peca.3mf")]),
    "registro": lambda pasta: rg.main(["linha"]),
    "detectar_modeladores": lambda pasta: dm.main(["--tipo", "preciso"]),
    "status": lambda pasta: st.main([]),
    "agrupar": lambda pasta: agrupar.main([str(pasta / "bruto.3mf"), str(pasta / "final.3mf")]),
    "config": lambda pasta: cfg.main(["mostrar"]),
}


@pytest.mark.parametrize("script", MAINS)
@pytest.mark.parametrize("conteudo", ["{ruim", "[]"])
def test_scripts_devolvem_json_de_erro(arquivo, tmp_path, capsys, script, conteudo):
    arquivo.write_text(conteudo, encoding="utf-8")

    codigo = MAINS[script](tmp_path)

    assert codigo == 2
    saida = json.loads(capsys.readouterr().out)
    assert "config.json" in saida["erro"]


def test_status_com_segredos_invalido(arquivo, capsys):
    cfg.caminho_segredos().write_text("{ruim", encoding="utf-8")

    assert st.main([]) == 2
    assert "segredos.json" in json.loads(capsys.readouterr().out)["erro"]


def test_diagnostico_continua_com_config_invalido(arquivo, capsys, monkeypatch):
    arquivo.write_text("{ruim", encoding="utf-8")
    monkeypatch.setattr(dg, "testar_mcp", lambda url: {"estado": "porta_fechada", "detalhe": "x"})

    assert dg.main() == 0

    saida = json.loads(capsys.readouterr().out)
    assert "config.json" in saida["config"]["erro"]
    assert saida["maquina"] == cfg.PADRAO["maquina"]


def test_diagnostico_sem_erro_de_config(arquivo, capsys, monkeypatch):
    monkeypatch.setattr(dg, "testar_mcp", lambda url: {"estado": "porta_fechada", "detalhe": "x"})

    assert dg.main() == 0

    assert json.loads(capsys.readouterr().out)["config"] == {"erro": None}
