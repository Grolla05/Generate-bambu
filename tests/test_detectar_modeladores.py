"""Testa a escolha do modelador: a tabela é o contrato do passo 0."""

import json
import os

import config as cfg
import detectar_modeladores as dm
import pytest

casos = [
    # fusion, blender, tipo, preferido, conectado, usos, esperado
    (True, True, "preciso", "blender", False, {}, "fusion"),
    (True, False, "preciso", None, False, {}, "fusion"),
    (False, True, "preciso", None, False, {}, None),
    (True, True, "organico", "fusion", True, {}, "blender"),
    (True, False, "organico", None, False, {}, "fusion"),
    (False, True, "organico", None, False, {}, "blender"),
    (True, True, "qualquer", "blender", True, {}, "blender"),
    (True, True, "qualquer", None, True, {}, "fusion"),
    (True, True, "qualquer", None, False, {"fusion": 2, "blender": 1}, "fusion"),
    (True, True, "qualquer", None, False, {"fusion": 1, "blender": 2}, "blender"),
    (True, False, "qualquer", None, False, {}, "fusion"),
    (False, True, "qualquer", None, False, {}, "blender"),
]


@pytest.mark.parametrize("fusion, blender, tipo, preferido, conectado, usos, esperado", casos)
def test_tabela_de_escolha(fusion, blender, tipo, preferido, conectado, usos, esperado):
    r = dm.escolher(fusion, blender, tipo, preferido, conectado, usos)

    assert r["modelador"] == esperado
    assert r["motivo"]


def test_preciso_sem_fusion_nao_troca_em_silencio():
    r = dm.escolher(False, True, "preciso")

    assert r["modelador"] is None and r["perguntar"] is False
    assert "não troque" in r["motivo"]


def test_duvida_pergunta_uma_vez():
    r = dm.escolher(True, True, "qualquer", usos={"blender": 5})

    assert r["modelador"] is None and r["perguntar"] is True
    assert "modelador.preferido" in r["motivo"]


def test_nenhum_instalado():
    r = dm.escolher(False, False, "qualquer")

    assert r["modelador"] is None and r["perguntar"] is False


com_3dbuilds = [
    # fusion, blender, tipo, preferido, esperado
    (True, True, "preciso", None, "3dbuilds"),
    (True, True, "organico", None, "3dbuilds"),
    (True, True, "qualquer", None, "3dbuilds"),
    (False, False, "qualquer", None, "3dbuilds"),
    (True, True, "qualquer", "3dbuilds", "3dbuilds"),
    (True, True, "preciso", "fusion", "fusion"),
    (True, True, "organico", "blender", "blender"),
    (True, True, "preciso", "blender", "3dbuilds"),
    (False, True, "qualquer", "fusion", None),
    (True, True, "litofania", None, "blender"),
    (True, False, "litofania", None, None),
]


@pytest.mark.parametrize("fusion, blender, tipo, preferido, esperado", com_3dbuilds)
def test_tabela_com_3d_builds(fusion, blender, tipo, preferido, esperado):
    r = dm.escolher(fusion, blender, tipo, preferido, builds_3d=True)

    assert r["modelador"] == esperado
    assert r["motivo"]


def test_preferido_ausente_pergunta_antes_de_ir_para_o_3d_builds():
    r = dm.escolher(False, True, "qualquer", "fusion", builds_3d=True)

    assert r["perguntar"] is True and "não troque" in r["motivo"]


def test_sem_3d_builds_a_preferencia_por_ele_e_ignorada():
    r = dm.escolher(True, False, "qualquer", "3dbuilds")

    assert r["modelador"] == "fusion"


@pytest.mark.parametrize("flag, esperado", [([], "fusion"), (["--builds-3d"], "3dbuilds")])
def test_main_so_usa_o_3d_builds_com_a_flag(flag, esperado, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setattr(dm, "achar_fusion", lambda: "C:/falso/Fusion360.exe")
    monkeypatch.setattr(dm, "achar_blender", lambda _config: None)
    monkeypatch.setattr(dm.diagnostico, "testar_mcp", lambda _url: {"estado": "porta_fechada"})

    assert dm.main(["--tipo", "qualquer", *flag]) == 0
    assert json.loads(capsys.readouterr().out)["escolha"]["modelador"] == esperado


def _config(exe=None):
    config = json.loads(json.dumps(cfg.PADRAO))
    config["modelador"]["blender_exe"] = exe
    return config


def test_blender_da_config_vem_primeiro(tmp_path):
    exe = tmp_path / "blender.exe"
    exe.touch()

    assert dm.achar_blender(_config(str(exe))) == str(exe)


def test_blender_configurado_que_sumiu(tmp_path):
    assert dm.achar_blender(_config(str(tmp_path / "x.exe"))) is None


def test_blender_vem_da_busca(tmp_path, monkeypatch):
    exe = tmp_path / "blender.exe"
    exe.touch()
    monkeypatch.setattr(dm.shutil, "which", lambda _: None)

    assert dm.achar_blender(_config(), busca=(lambda: None, lambda: str(exe))) == str(exe)


def test_sem_blender(monkeypatch):
    monkeypatch.setattr(dm.shutil, "which", lambda _: None)

    assert dm.achar_blender(_config(), busca=()) is None


def test_fusion_fica_no_webdeploy(tmp_path, monkeypatch):
    exe = tmp_path / "Autodesk/webdeploy/production/abc/Fusion360.exe"
    exe.parent.mkdir(parents=True)
    exe.touch()
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert dm.achar_fusion() == str(exe)


def test_uso_do_blender_vem_dos_recentes(tmp_path, monkeypatch):
    arquivo = tmp_path / "Blender Foundation/Blender/5.2/config/recent-files.txt"
    arquivo.parent.mkdir(parents=True)
    arquivo.touch()
    monkeypatch.setenv("APPDATA", str(tmp_path))

    assert dm.uso_blender() == arquivo.stat().st_mtime


def test_uso_do_fusion_vem_das_pastas_de_usuario(tmp_path, monkeypatch):
    base = tmp_path / "Autodesk/Autodesk Fusion 360"
    usuario = base / "Y9Y2VY54L3HLCZLU"
    (usuario / "W.login").mkdir(parents=True)
    (usuario / "Options").mkdir()
    os.utime(usuario / "W.login", (1000, 1000))
    os.utime(usuario / "Options", (2000, 2000))
    for nome in ("UnknownUser", "CER_AutoPop", "CrashRecovery", "Electron"):
        (base / nome / "item").mkdir(parents=True)
        os.utime(base / nome / "item", (9000, 9000))
    (base / "lrp_storage.sqlite").touch()
    os.utime(base / "lrp_storage.sqlite", (9000, 9000))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert dm.uso_fusion() == 2000


def test_uso_do_fusion_sem_pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert dm.uso_fusion() is None


def test_uso_do_fusion_sem_localappdata(monkeypatch):
    monkeypatch.delenv("LOCALAPPDATA", raising=False)

    assert dm.uso_fusion() is None


@pytest.mark.parametrize("fusion, blender, esperado", [(2, 1, "fusion"), (1, 2, "blender")])
def test_main_escolhe_o_usado_por_ultimo(fusion, blender, esperado, tmp_path, monkeypatch,
                                         capsys):
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(tmp_path / "config.json"))
    monkeypatch.setattr(dm, "achar_fusion", lambda: "C:/falso/Fusion360.exe")
    monkeypatch.setattr(dm, "achar_blender", lambda _config: "C:/falso/blender.exe")
    monkeypatch.setattr(dm.diagnostico, "testar_mcp", lambda _url: {"estado": "porta_fechada"})
    monkeypatch.setattr(dm, "uso_fusion", lambda: fusion)
    monkeypatch.setattr(dm, "uso_blender", lambda: blender)

    assert dm.main(["--tipo", "qualquer"]) == 0
    escolha = json.loads(capsys.readouterr().out)["escolha"]

    assert escolha["modelador"] == esperado
    assert escolha["motivo"] == "Foi o usado por último."
