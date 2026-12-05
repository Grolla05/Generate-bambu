"""Testa o fatiamento com um executor falso, sem Bambu Studio."""

import json
import subprocess
from datetime import datetime, timedelta, timezone
import zipfile
from pathlib import Path

import bambu_3mf
import config as cfg
import fatiar as ft
import perfis
import projeto_bambu as pb
import pytest
from agrupar_3mf import montar_3mf

CUBO = [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0),
        (0, 0, 2), (10, 0, 2), (10, 10, 2), (0, 10, 2)]
TRIS = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
        (3, 7, 6), (3, 6, 2), (0, 4, 7), (0, 7, 3), (1, 2, 6), (1, 6, 5)]
SLICE_INFO = (
    '<config><plate><metadata key="index" value="1"/>'
    '<metadata key="prediction" value="2059"/><metadata key="weight" value="8.15"/>'
    '{warning}'
    '<filament id="1" type="PLA" color="#E8B647" used_m="1.46" used_g="4.43"/>'
    '<filament id="2" type="PLA" color="#1A73E8" used_m="0.73" used_g="{g2}"/>'
    '<layer_filament_lists><layer_filament_list filament_list="0" layer_ranges="0 23"/>'
    '</layer_filament_lists></plate></config>'
)


def _slot(nome, cor, x0=0.0):
    verts = [(x + x0, y, z) for x, y, z in CUBO]
    return {"slot": nome, "cor": cor, "verts": verts, "tris": TRIS, "corpos": [nome]}


@pytest.fixture
def perfis_bbl(tmp_path):
    raiz = tmp_path / "Bambu" / "resources" / "profiles" / "BBL"
    arquivos = {
        "machine/base.json": {"name": "base", "printable_height": "250"},
        "machine/inc.json": {"name": "inc", "machine_start_gcode": "G28"},
        "machine/a1.json": {"name": "A1", "inherits": "base", "include": ["inc"],
                            "type": "machine", "nozzle_diameter": ["0.4"]},
        "process/base.json": {"name": "pbase", "wall_loops": "2", "layer_height": "0.2",
                              "brim_width": "5", "default_acceleration": ["10000"],
                              "outer_wall_acceleration": ["5000"], "outer_wall_speed": ["200"],
                              "sparse_infill_density": "15%", "enable_support": "0",
                              "support_type": "normal(auto)"},
        "process/fina.json": {"name": "Fina", "inherits": "pbase", "layer_height": "0.12",
                              "compatible_printers": ["A1"]},
        "filament/pla.json": {"name": "PLA", "filament_id": "GFA00", "type": "filament",
                              "nozzle_temperature": ["220"], "filament_type": ["PLA"]},
    }
    for rel, dados in arquivos.items():
        caminho = raiz / rel
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps(dados), encoding="utf-8")
    return raiz


@pytest.fixture
def config():
    c = json.loads(json.dumps(cfg.PADRAO))
    c["bambu_studio"].update(impressora="A1", processo="Fina", filamento_padrao="PLA")
    return c


@pytest.fixture
def bambu(perfis_bbl):
    return {"exe": str(perfis_bbl.parents[2] / "bambu-studio.exe"), "versao": "02.08.03.66"}


@pytest.fixture
def entrada(tmp_path):
    arquivo = tmp_path / "chaveiro.3mf"
    slots = [_slot("slot1", "#E8B647FF"), _slot("slot2", "#1A73E8FF", 20)]
    montar_3mf(slots, str(arquivo))
    return arquivo


def executor(respostas=None, g2="2.20", warning="", largura=30.0):
    """Falso `subprocess.run`: grava o que o CLI gravaria e guarda os comandos."""
    respostas = list(respostas or [0])
    comandos = []

    def executar(comando, cwd, **_):
        comandos.append(comando)
        codigo = respostas.pop(0)
        (cwd / "result.json").write_text(json.dumps({
            "return_code": codigo, "error_string": "falhou",
            "sliced_plates": [{"objects": [{"bbox": {"width": largura, "depth": 10.0,
                                                     "height": 2.0}}]}],
        }), encoding="utf-8")
        if codigo == 0:
            with zipfile.ZipFile(cwd / "projeto.3mf") as z:
                ajustes = z.read("Metadata/project_settings.config")
            with zipfile.ZipFile(cwd / ft.ARQUIVO_FATIADO, "w") as z:
                z.writestr("Metadata/slice_info.config",
                           SLICE_INFO.format(g2=g2, warning=warning))
                z.writestr("Metadata/project_settings.config", ajustes)
        return subprocess.CompletedProcess(comando, 0)

    executar.comandos = comandos
    return executar


def test_fatia_e_devolve_relatorio(entrada, config, bambu):
    r = ft.processar(entrada, config, bambu, executar=executor())

    assert r["arquivo"].endswith("_fatiados\\chaveiro\\chaveiro.gcode.3mf") or r[
        "arquivo"
    ].endswith("_fatiados/chaveiro/chaveiro.gcode.3mf")
    assert r["tempo_s"] == 2059
    assert r["peso_g"] == 8.15
    assert r["camadas"] == 24
    assert r["camada_mm"] == 0.12
    assert r["dimensoes_mm"] == [30.0, 10.0, 2.0]
    assert r["filamentos"] == [{"slot": "slot1", "cor": "#E8B647", "g": 4.43},
                               {"slot": "slot2", "cor": "#1A73E8", "g": 2.2}]
    assert r["avisos"] == []


def test_so_sobra_o_fatiado_na_pasta(entrada, config, bambu):
    ft.processar(entrada, config, bambu, executar=executor())

    pasta = entrada.parent / "_fatiados" / "chaveiro"
    assert sorted(p.name for p in pasta.iterdir()) == ["chaveiro.gcode.3mf", "chaveiro.png"]


def test_comando_fatia_so_a_placa_um_sem_rearranjar(entrada, config, bambu):
    executar = executor()

    ft.processar(entrada, config, bambu, executar=executar)

    comando = executar.comandos[0]
    assert comando[comando.index("--slice") + 1] == "1"
    assert comando[comando.index("--arrange") + 1] == "0"


def test_comando_nunca_envia_para_impressora(entrada, config, bambu):
    executar = executor()

    ft.processar(entrada, config, bambu, executar=executar)

    texto = " ".join(executar.comandos[0]).lower()
    assert "--send" not in texto and "ftp" not in texto and "mqtt" not in texto


def test_torre_desce_quando_sai_da_mesa(entrada, config, bambu):
    executar = executor([-104, 0])

    ft.processar(entrada, config, bambu, executar=executar)

    assert len(executar.comandos) == 2


def test_recusa_definitiva_nao_repete(entrada, config, bambu):
    executar = executor([-51])

    with pytest.raises(ft.ErroFatiamento, match="código -51") as erro:
        ft.processar(entrada, config, bambu, executar=executar)

    assert erro.value.codigo == -51
    assert len(executar.comandos) == 1


def test_torre_sem_lugar_em_nenhuma_altura(entrada, config, bambu):
    with pytest.raises(ft.ErroFatiamento, match="torre de purga"):
        ft.processar(entrada, config, bambu, executar=executor([-101, -101, -101]))


def test_filamento_sem_gramas_e_erro(entrada, config, bambu):
    with pytest.raises(ft.ErroFatiamento, match="filamentos usados"):
        ft.processar(entrada, config, bambu, executar=executor(g2="0"))


def test_dimensao_divergente_e_erro(entrada, config, bambu):
    with pytest.raises(ft.ErroFatiamento, match="Dimensões"):
        ft.processar(entrada, config, bambu, executar=executor(largura=3.0))


def test_camada_divergente_e_erro():
    resumo = bambu_3mf.Resumo3mf(fatiado=True, camada_mm=0.2)

    with pytest.raises(ft.ErroFatiamento, match="Camada"):
        ft.conferir(resumo, None, [1, 1, 1], 0.12, [])


def test_sem_result_json(tmp_path):
    def executar(comando, **_):
        return subprocess.CompletedProcess(comando, 3221225477)

    with pytest.raises(ft.ErroFatiamento, match="não gerou result.json"):
        ft.fatiar("b.exe", tmp_path / "p.3mf", tmp_path, executar=executar)


def test_tempo_limite(tmp_path):
    def executar(comando, **_):
        raise subprocess.TimeoutExpired(comando, 1)

    with pytest.raises(ft.ErroFatiamento, match="tempo limite"):
        ft.fatiar("b.exe", tmp_path / "p.3mf", tmp_path, executar=executar)


def test_exe_que_nao_executa(tmp_path):
    def executar(comando, **_):
        raise OSError("sem acesso")

    with pytest.raises(ft.ErroFatiamento, match="Não foi possível executar"):
        ft.fatiar("b.exe", tmp_path / "p.3mf", tmp_path, executar=executar)


def test_aviso_de_timelapse_e_ignorado_e_outro_nao(entrada, config, bambu):
    avisos = ('<warning msg="not_support_traditional_timelapse" level="2"/>'
              '<warning msg="outro_aviso" level="1"/>')

    r = ft.processar(entrada, config, bambu, executar=executor(warning=avisos))

    assert r["avisos"] == ["outro_aviso"]


def test_avisa_versao_nao_testada(entrada, config, bambu):
    bambu["versao"] = "03.00.00.00"

    r = ft.processar(entrada, config, bambu, executar=executor())

    assert any("03.00.00.00" in a for a in r["avisos"])


def test_versao_desconhecida_avisa_e_nao_finge_ser_a_testada(entrada, config, bambu):
    bambu["versao"] = None

    r = ft.processar(entrada, config, bambu, executar=executor())

    assert any("desconhecida" in a and "02.08.03.66" in a for a in r["avisos"])


def test_versao_testada_nao_avisa(entrada, config, bambu):
    r = ft.processar(entrada, config, bambu, executar=executor())

    assert not any("Bambu Studio" in a for a in r["avisos"])


def test_recusa_peca_acima_do_limite_da_maquina(entrada, config, bambu):
    config["maquina"]["limite_mm"] = 20

    with pytest.raises(pb.ErroPeca, match="não cabe"):
        ft.processar(entrada, config, bambu, executar=executor())


def test_recusa_mais_slots_que_a_maquina_tem(entrada, config, bambu):
    config["maquina"]["slots"] = 1

    with pytest.raises(ValueError, match="fora de 1 a 1"):
        ft.processar(entrada, config, bambu, executar=executor())


def test_torre_acompanha_a_mesa(entrada, config, bambu):
    config["maquina"]["mesa_mm"] = 128

    r = ft.processar(entrada, config, bambu, executar=executor())

    with zipfile.ZipFile(r["arquivo"]) as z:
        projeto = json.loads(z.read("Metadata/project_settings.config"))
    assert float(projeto["wipe_tower_y"][0]) == pytest.approx(207.957 / 2, abs=0.001)


def test_main_sem_bambu_studio(entrada, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(tmp_path / "c.json"))
    monkeypatch.setattr(ft.diagnostico, "achar_bambu_studio",
                        lambda _: {"exe": None, "versao": None, "origem": None})

    assert ft.main([str(entrada)]) == 4
    assert "não encontrado" in capsys.readouterr().out


def test_main_entrada_invalida(tmp_path, monkeypatch, bambu):
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(tmp_path / "c.json"))
    monkeypatch.setattr(ft.diagnostico, "achar_bambu_studio", lambda _: bambu)

    assert ft.main([str(tmp_path / "nao-existe.3mf")]) == 2


def test_move_travado_grava_com_nome_alternativo(entrada, config, bambu, monkeypatch):
    mover = ft.shutil.move
    chamadas = []

    def move_travado(origem, destino):
        chamadas.append(destino)
        if len(chamadas) == 1:
            raise PermissionError("arquivo em uso")
        return mover(origem, destino)

    monkeypatch.setattr(ft.shutil, "move", move_travado)

    r = ft.processar(entrada, config, bambu, executar=executor())

    arquivo = Path(r["arquivo"])
    assert arquivo.exists()
    assert arquivo.name != "chaveiro.gcode.3mf"
    assert arquivo.name.startswith("chaveiro ") and arquivo.name.endswith(".gcode.3mf")
    assert any("travado" in a and "arquivo em uso" in a and arquivo.name in a
               for a in r["avisos"])


def test_move_sempre_travado_e_erro(entrada, config, bambu, monkeypatch):
    def move_travado(origem, destino):
        raise PermissionError("arquivo em uso")

    monkeypatch.setattr(ft.shutil, "move", move_travado)

    with pytest.raises(ft.ErroFatiamento, match="arquivo em uso"):
        ft.processar(entrada, config, bambu, executar=executor())


def test_main_abrir_falhando_ainda_imprime_relatorio(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(tmp_path / "c.json"))
    monkeypatch.setattr(ft.diagnostico, "achar_bambu_studio",
                        lambda _: {"exe": "x.exe", "versao": None, "origem": "config"})
    monkeypatch.setattr(ft, "processar", lambda *_, **__: {"arquivo": "a.gcode.3mf", "avisos": []})
    monkeypatch.setattr(ft.registro, "anotar", lambda *_, **__: {"id": "A01"})

    def popen_quebrado(*_, **__):
        raise OSError("exe sumiu")

    monkeypatch.setattr(ft.subprocess, "Popen", popen_quebrado)

    assert ft.main([str(tmp_path / "chaveiro.3mf"), "--abrir"]) == 0

    saida = json.loads(capsys.readouterr().out)
    assert saida["arquivo"] == "a.gcode.3mf"
    assert any("Não abri no Bambu Studio" in a and "exe sumiu" in a for a in saida["avisos"])


def test_config_projeto_tem_um_valor_por_filamento(perfis_bbl, config):
    c = perfis.config_projeto(perfis_bbl, config["bambu_studio"], ["#111111", "#222222"],
                              "02.08.03.66", 160.0)

    assert c["filament_map"] == ["1", "1"]
    assert c["filament_self_index"] == ["1", "2"]
    assert c["filament_ids"] == ["GFA00", "GFA00"]
    assert c["nozzle_temperature"] == ["220", "220"]
    assert c["filament_colour"] == ["#111111", "#222222"]
    assert c["layer_height"] == "0.12"
    assert c["initial_layer_print_height"] == "0.24"
    assert c["printable_height"] == "250"
    assert c["machine_start_gcode"] == "G28"
    assert c["print_compatible_printers"] == ["A1"]
    assert c["wipe_tower_y"] == ["160.0", "160.0"]
    assert "inherits" not in c and "include" not in c and "type" not in c


def test_perfis_sao_varridos_uma_vez_mesmo_com_tres_tentativas_de_torre(
    entrada, config, bambu, monkeypatch
):
    perfis._indice.cache_clear()
    varridas = []
    original = Path.rglob

    def contar(self, padrao):
        varridas.append(self.name)
        return original(self, padrao)

    monkeypatch.setattr(Path, "rglob", contar)

    with pytest.raises(ft.ErroFatiamento, match="torre de purga"):
        ft.processar(entrada, config, bambu, executar=executor([-101, -101, -101]))

    assert sorted(varridas) == ["filament", "machine", "process"]


def test_perfil_com_bom_e_indexado(perfis_bbl):
    perfis._indice.cache_clear()
    arquivo = perfis_bbl / "process" / "bom.json"
    arquivo.write_text(json.dumps({"name": "ComBOM", "layer_height": "0.16"}),
                       encoding="utf-8-sig")

    assert perfis.resolver(perfis_bbl, "process", "ComBOM")["layer_height"] == "0.16"


def test_com_torre_nao_altera_a_base(perfis_bbl, config):
    base = perfis.config_base(perfis_bbl, config["bambu_studio"], ["#111111"], "02.08.03.66")

    um, dois = perfis.com_torre(base, 100), perfis.com_torre(base, 200)

    assert "wipe_tower_y" not in base
    assert (um["wipe_tower_y"], dois["wipe_tower_y"]) == (["100", "100"], ["200", "200"])


def test_perfil_inexistente(perfis_bbl):
    with pytest.raises(perfis.ErroPerfil, match="não encontrado"):
        perfis.resolver(perfis_bbl, "process", "Nada")


@pytest.mark.parametrize(
    "largura, profundidade, n, y_torre, esperado",
    [
        (60, 30, 3, 207.957, (98, 113)),       # pequena: centrada
        (40, 40, 1, 207.957, (108, 108)),      # uma cor: sem torre
        (246, 123, 3, 207.957, (5, 66.5)),     # larga e rasa: passa embaixo da torre
        (170, 170, 2, 207.957, (43, 32.957)),  # desce: é o menor deslocamento
        (190, 190, 2, 207.957, (33, 12.957)),
        (150, 240, 2, 207.957, (60, 8)),       # alta demais para descer: anda em X
    ],
)
def test_posicionar(largura, profundidade, n, y_torre, esperado):
    assert pb.posicionar(largura, profundidade, n, y_torre) == pytest.approx(esperado)


def test_posicionar_sem_lugar_para_a_torre():
    assert pb.posicionar(200, 200, 2, 207.957) is None


def test_posicionar_na_mesa_pequena():
    assert pb.posicionar(100, 100, 1, 150.0, 180) == (40, 40)
    assert pb.maior_lado_multicor(180) == 117


def test_uma_cor_ocupa_a_mesa_toda():
    assert pb.posicionar(250, 250, 1, 207.957) == (3, 3)


def test_projeto_tem_uma_parte_por_slot(tmp_path):
    slots = [_slot("slot1", None), _slot("slot3", None, 20)]
    arquivo = tmp_path / "p.3mf"

    pb.gravar_projeto(slots, arquivo, {"layer_height": "0.12"}, 'peça "x"', "02.08.03.66", (10, 20))

    with zipfile.ZipFile(arquivo) as z:
        raiz = z.read("3D/3dmodel.model").decode()
        ajustes = z.read("Metadata/model_settings.config").decode()
        objetos = z.read("3D/Objects/object_1.model").decode()
    assert "BambuStudio-02.08.03.66" in raiz
    assert raiz.count("<component ") == 2
    assert "25.000000 25.000000 0" in raiz or "25.000000 25.000000" in raiz
    assert ajustes.count("<part ") == 2
    assert '<metadata key="extruder" value="2"/>' in ajustes
    assert 'value="slot3"' in ajustes
    assert objetos.count("<object ") == 2


def test_projeto_leva_a_base_para_z_zero(tmp_path):
    slots = [{"slot": "slot1", "cor": None, "tris": TRIS, "corpos": ["a"],
              "verts": [(x, y, z + 5) for x, y, z in CUBO]}]
    arquivo = tmp_path / "p.3mf"

    pb.gravar_projeto(slots, arquivo, {}, "p", "1", (0, 0))

    with zipfile.ZipFile(arquivo) as z:
        assert 'z="0.000000"' in z.read("3D/Objects/object_1.model").decode()


def test_ler_3mf_recusa_entidades(tmp_path):
    arquivo = tmp_path / "a.3mf"
    with zipfile.ZipFile(arquivo, "w") as z:
        z.writestr(bambu_3mf.SLICE_INFO, '<!DOCTYPE x [<!ENTITY a "b">]><config/>')

    with pytest.raises(bambu_3mf.Erro3mf, match="DTD"):
        bambu_3mf.ler_3mf(arquivo)


def test_ler_3mf_sem_fatiar(tmp_path):
    arquivo = tmp_path / "a.3mf"
    with zipfile.ZipFile(arquivo, "w") as z:
        z.writestr(bambu_3mf.SLICE_INFO, "<config><header/></config>")

    assert bambu_3mf.ler_3mf(arquivo).fatiado is False


def test_ler_3mf_corrompido(tmp_path):
    arquivo = tmp_path / "a.3mf"
    arquivo.write_bytes(b"nada")

    with pytest.raises(bambu_3mf.Erro3mf):
        bambu_3mf.ler_3mf(arquivo)


@pytest.mark.parametrize("valor, esperado", [("#e8b647", "#E8B647"), ("E8B647FF", "#E8B647")])
def test_normalizar_hex(valor, esperado):
    assert bambu_3mf.normalizar_hex(valor) == esperado


@pytest.fixture
def perfis_materiais(perfis_bbl):
    extras = {
        "filament/petg.json": {"name": "PETG", "filament_id": "GFG00", "type": "filament",
                               "nozzle_temperature": ["255"], "filament_type": ["PETG"],
                               "textured_plate_temp": ["70"]},
        "filament/tpu.json": {"name": "TPU", "filament_id": "GFU00", "type": "filament",
                              "nozzle_temperature": ["230"], "filament_type": ["TPU"],
                              "textured_plate_temp": ["35"]},
    }
    for rel, dados in extras.items():
        (perfis_bbl / rel).write_text(json.dumps(dados), encoding="utf-8")
    pla = json.loads((perfis_bbl / "filament/pla.json").read_text(encoding="utf-8"))
    pla["textured_plate_temp"] = ["65"]
    (perfis_bbl / "filament/pla.json").write_text(json.dumps(pla), encoding="utf-8")
    return perfis_bbl


def test_config_base_com_um_perfil_por_slot(perfis_materiais):
    secao = {"impressora": "A1", "processo": "Fina", "filamento_padrao": "PLA",
             "mesa": "Textured PEI Plate"}

    c = perfis.config_base(perfis_materiais, secao, ["#FFFFFF", "#000000"], "1", ["PLA", "PETG"])

    assert c["filament_settings_id"] == ["PLA", "PETG"]
    assert c["filament_ids"] == ["GFA00", "GFG00"]
    assert c["nozzle_temperature"] == ["220", "255"]
    assert c["filament_type"] == ["PLA", "PETG"]


def test_config_base_sem_perfis_repete_o_padrao(perfis_materiais):
    secao = {"impressora": "A1", "processo": "Fina", "filamento_padrao": "PLA",
             "mesa": "Textured PEI Plate"}

    c = perfis.config_base(perfis_materiais, secao, ["#FFFFFF", "#000000"], "1")

    assert c["filament_settings_id"] == ["PLA", "PLA"]


def test_combinacoes_ruins_viram_aviso(perfis_materiais):
    assert perfis.combinacoes(perfis_materiais, ["PLA", "PLA"]) == []
    avisos = perfis.combinacoes(perfis_materiais, ["PLA", "PETG"])
    assert any("PETG" in a and "grudam" in a for a in avisos)
    avisos = perfis.combinacoes(perfis_materiais, ["PLA", "TPU"])
    assert any("TPU" in a for a in avisos)
    assert any("Temperaturas de mesa" in a for a in avisos)


def test_ler_materiais():
    assert ft.ler_materiais("slot1=PLA, slot2=PLA Silk") == {"slot1": "PLA", "slot2": "PLA Silk"}
    assert ft.ler_materiais(None) == {}
    for ruim in ("slot1", "slot1=", "cor=PLA", "slotx=PLA"):
        with pytest.raises(ValueError, match="slotN=MATERIAL"):
            ft.ler_materiais(ruim)


def test_material_vira_perfil_do_preset():
    c = json.loads(json.dumps(cfg.PADRAO))

    assert cfg.perfil_do_material("petg", c) == "Bambu PETG HF @BBL A1"
    assert cfg.perfil_do_material("PLA Silk", c) == "Bambu PLA Silk+ @BBL A1"
    assert cfg.perfil_do_material("Meu PLA @BBL A1", c) == "Meu PLA @BBL A1"
    c["bambu_studio"]["filamentos"] = {"PETG": "Outro PETG @BBL A1"}
    assert cfg.perfil_do_material("PETG", c) == "Outro PETG @BBL A1"
    with pytest.raises(ValueError, match="material desconhecido"):
        cfg.perfil_do_material("Madeira", c)


def test_todo_preset_tem_os_mesmos_materiais():
    for nome, preset in cfg.MAQUINAS.items():
        assert set(preset["filamentos"]) == {"PLA", "PLA Matte", "PLA Silk", "PETG", "TPU"}, nome
        assert preset["filamentos"]["PLA"] == preset["filamento_padrao"], nome


def test_fatia_com_material_por_slot(entrada, config, bambu, perfis_materiais):
    config["bambu_studio"]["filamentos"] = {"PETG": "PETG"}
    executar = executor()

    r = ft.processar(entrada, config, bambu, materiais={"slot2": "PETG"}, executar=executar)

    assert r["perfis_filamento"] == {"slot1": "PLA", "slot2": "PETG"}
    assert any("grudam" in a for a in r["avisos"])
    projeto = next((entrada.parent / "_fatiados" / "chaveiro").glob("*.gcode.3mf"))
    with zipfile.ZipFile(projeto) as z:
        ajustes = json.loads(z.read("Metadata/project_settings.config"))
    assert ajustes["filament_settings_id"] == ["PLA", "PETG"]


def test_material_de_slot_que_nao_existe(entrada, config, bambu):
    with pytest.raises(ValueError, match="slot9"):
        ft.processar(entrada, config, bambu, materiais={"slot9": "PLA"}, executar=executor())
def _foto_ams(tmp_path, monkeypatch, bandejas, horas=0):
    config_arquivo = tmp_path / "cfg" / "config.json"
    config_arquivo.parent.mkdir()
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(config_arquivo))
    data = datetime.now(timezone.utc) - timedelta(hours=horas)
    (config_arquivo.parent / "ams.json").write_text(json.dumps(
        {"data": data.isoformat(), "bandejas": bandejas}), encoding="utf-8")


def _b(slot, cor):
    return {"slot": slot, "cor": cor, "material": "PLA", "em_uso": False, "vazia": False}


def test_ams_poe_cada_slot_na_bandeja_da_cor(entrada, config, bambu, tmp_path, monkeypatch):
    _foto_ams(tmp_path, monkeypatch, [_b(1, "#1A73E8"), _b(2, "#E8B647")])

    r = ft.processar(entrada, config, bambu, ams=True, executar=executor())

    assert r["ams"]["bandeja"] == {"slot1": 2, "slot2": 1}
    assert r["ams"]["faltando"] == []
    # o filamento 2 do fatiado é o do slot1
    assert r["filamentos"][0] == {"slot": "slot1", "cor": "#1A73E8", "g": 2.2}
    projeto = next((entrada.parent / "_fatiados" / "chaveiro").glob("*.gcode.3mf"))
    with zipfile.ZipFile(projeto) as z:
        ajustes = json.loads(z.read("Metadata/project_settings.config"))
    assert ajustes["filament_colour"] == ["#1A73E8", "#E8B647"]


def test_ams_avisa_carretel_que_falta_e_foto_velha(entrada, config, bambu, tmp_path,
                                                    monkeypatch):
    _foto_ams(tmp_path, monkeypatch, [_b(1, "#E8B647"), _b(2, "#000000")], horas=3)

    r = ft.processar(entrada, config, bambu, ams=True, executar=executor())

    assert r["ams"]["faltando"][0]["slot"] == "slot2"
    assert any("bandeja 2" in a for a in r["avisos"])
    assert any("min atrás" in a for a in r["avisos"])


def test_ams_sem_foto_pede_o_status(entrada, config, bambu, tmp_path, monkeypatch):
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(tmp_path / "vazio" / "config.json"))

    with pytest.raises(ValueError, match="status.py --salvar"):
        ft.processar(entrada, config, bambu, ams=True, executar=executor())


def test_material_do_perfil():
    assert ft._material_do_perfil("Bambu PLA Basic @BBL A1") == "PLA"
    assert ft._material_do_perfil("Bambu PETG HF @BBL A1") == "PETG"
    assert ft._material_do_perfil("Generic") is None
def test_grade_uma_copia_e_o_posicionar_de_sempre():
    assert pb.grade(40, 40, 1, 1, 207.957) == ([(108, 108)], 1)
    assert pb.grade(200, 200, 1, 2, 207.957) == ([], 0)


def test_grade_doze_chaveiros_em_bloco_sem_sobrepor():
    posicoes, cabem = pb.grade(30, 10, 12, 2, 207.957)

    assert len(posicoes) == 12 and cabem >= 12
    for i, (xa, ya) in enumerate(posicoes):
        assert pb.MARGEM_MM <= xa and xa + 30 <= 256 - pb.MARGEM_MM
        assert pb.MARGEM_MM <= ya and ya + 10 <= 256 - pb.MARGEM_MM
        for xb, yb in posicoes[i + 1:]:
            assert abs(xa - xb) >= 30 + pb.ESPACO_COPIAS_MM - 1e-9 or \
                abs(ya - yb) >= 10 + pb.ESPACO_COPIAS_MM - 1e-9


@pytest.mark.parametrize("n_slots", [1, 2])
def test_grade_nao_cabe_diz_quantas_cabem(n_slots):
    posicoes, cabem = pb.grade(80, 80, 12, n_slots, 207.957)

    assert len(posicoes) == cabem < 12
    assert cabem == (9 if n_slots == 1 else 8)  # multicor perde a célula da torre


def test_grade_multicor_fica_fora_da_torre():
    posicoes, _ = pb.grade(80, 80, 8, 2, 207.957)

    for x0, y0 in posicoes:
        assert x0 >= pb.TORRE_X_MM or y0 + 80 <= 207.957 - pb.FOLGA_TORRE_MM


def test_projeto_com_copias_tem_um_item_e_uma_instancia_por_copia(tmp_path):
    arquivo = tmp_path / "p.3mf"

    pb.gravar_projeto([_slot("slot1", None)], arquivo, {}, "p", "1", [(10, 20), (30, 20)])

    with zipfile.ZipFile(arquivo) as z:
        raiz = z.read("3D/3dmodel.model").decode()
        ajustes = z.read("Metadata/model_settings.config").decode()
    assert raiz.count("<item ") == 2 and raiz.count('objectid="2"') == 2
    assert "15.000000 25.000000 0" in raiz and "35.000000 25.000000 0" in raiz
    assert ajustes.count("<model_instance>") == 2
    assert '<metadata key="instance_id" value="1"/>' in ajustes
    assert '<metadata key="identify_id" value="2"/>' in ajustes


def test_lote_relata_placa_e_por_unidade(entrada, config, bambu):
    r = ft.processar(entrada, config, bambu, copias=4, executar=executor())

    assert r["copias"] == 4
    assert r["peso_g"] == 8.15
    assert r["por_unidade"]["peso_g"] == pytest.approx(2.04, abs=0.01)
    assert r["por_unidade"]["tempo_s"] == pytest.approx(514.75)
    assert r["por_unidade"]["filamentos"][0] == {"slot": "slot1", "cor": "#E8B647", "g": 1.11}


def test_uma_copia_nao_muda_o_relatorio(entrada, config, bambu):
    r = ft.processar(entrada, config, bambu, copias=1, executar=executor())

    assert "copias" not in r and "por_unidade" not in r


def test_lote_que_nao_cabe_recusa_sem_fatiar(entrada, config, bambu):
    executar = executor()

    with pytest.raises(ft.ErroLote) as erro:
        ft.processar(entrada, config, bambu, copias=500, executar=executar)

    assert erro.value.pedidas == 500 and 0 < erro.value.cabem < 500
    assert erro.value.placas == -(-500 // erro.value.cabem)
    assert executar.comandos == []


def test_lote_maximo_fatia_as_que_cabem_e_avisa(entrada, config, bambu):
    r = ft.processar(entrada, config, bambu, copias=500, maximo=True, executar=executor())

    assert 1 < r["copias"] < 500
    assert any("de 500 cópias" in a for a in r["avisos"])


def test_copias_invalidas(entrada, config, bambu):
    with pytest.raises(ValueError, match="--copias"):
        ft.processar(entrada, config, bambu, copias=0, executar=executor())


def test_conferir_olha_todas_as_copias():
    resumo = bambu_3mf.Resumo3mf(True, 1, 1.0, 10, 0.12, [], [])

    with pytest.raises(ft.ErroFatiamento, match="Dimensões"):
        ft.conferir(resumo, [[10, 10, 2], [12, 10, 2]], [10, 10, 2], 0.12, [])


def test_ams_com_material_por_slot_segue_a_bandeja(entrada, config, bambu, perfis_materiais,
                                                    tmp_path, monkeypatch):
    _foto_ams(tmp_path, monkeypatch, [_b(1, "#1A73E8"), _b(2, "#E8B647")])
    config["bambu_studio"]["filamentos"] = {"PETG": "PETG"}

    r = ft.processar(entrada, config, bambu, ams=True, materiais={"slot2": "PETG"},
                     executar=executor())

    assert r["ams"]["bandeja"] == {"slot1": 2, "slot2": 1}
    projeto = next((entrada.parent / "_fatiados" / "chaveiro").glob("*.gcode.3mf"))
    with zipfile.ZipFile(projeto) as z:
        ajustes = json.loads(z.read("Metadata/project_settings.config"))
    # slot2 (PETG) foi para a bandeja 1: o filamento 1 do projeto é o PETG
    assert ajustes["filament_settings_id"] == ["PETG", "PLA"]


# --- boas práticas (F8) ---


def _projeto_fatiado(entrada):
    fatiado = next((entrada.parent / "_fatiados" / "chaveiro").glob("*.gcode.3mf"))
    with zipfile.ZipFile(fatiado) as z:
        return json.loads(z.read("Metadata/project_settings.config"))


def test_fatiar_aplica_brim_na_base_pequena(entrada, config, bambu):
    r = ft.processar(entrada, config, bambu, executar=executor())

    assert r["ajustes"]["chaves"]["brim_type"] == "outer_only"
    assert r["ajustes"]["intencao"] == "padrao"
    assert _projeto_fatiado(entrada)["brim_width"] == "5"


def test_sem_ajustes_e_o_projeto_de_antes(entrada, config, bambu):
    r = ft.processar(entrada, config, bambu, ajustar=False, executar=executor())

    assert "ajustes" not in r
    assert "brim_type" not in _projeto_fatiado(entrada)


def test_rapido_troca_para_0_24_e_avisa_relevo(entrada, config, bambu, perfis_bbl):
    for nome, camada in (("0.12mm Fine @BBL A1", "0.12"), ("0.24mm Draft @BBL A1", "0.24")):
        (perfis_bbl / "process" / f"{nome}.json").write_text(json.dumps(
            {"name": nome, "inherits": "pbase", "layer_height": camada}), encoding="utf-8")
    config["bambu_studio"]["processo"] = "0.12mm Fine @BBL A1"

    r = ft.processar(entrada, config, bambu, intencao="rapido", executar=executor())

    assert r["ajustes"]["processo"] == "0.24mm Draft @BBL A1"
    assert r["camada_mm"] == 0.24
    assert _projeto_fatiado(entrada)["initial_layer_print_height"] == "0.48"
    assert any("Camada de 0.24 mm" in a and "2.0" in a for a in r["avisos"])


def test_rapido_sem_o_perfil_usa_o_configurado_e_avisa(entrada, config, bambu, perfis_bbl):
    (perfis_bbl / "process" / "fina_bbl.json").write_text(json.dumps(
        {"name": "0.12mm Fine @BBL A1", "inherits": "pbase", "layer_height": "0.12"}),
        encoding="utf-8")
    config["bambu_studio"]["processo"] = "0.12mm Fine @BBL A1"

    r = ft.processar(entrada, config, bambu, intencao="rapido", executar=executor())

    assert r["ajustes"]["processo"] == "0.12mm Fine @BBL A1"
    assert any("não existe nesta instalação" in a for a in r["avisos"])


def test_intencao_invalida_no_fatiar(entrada, config, bambu):
    with pytest.raises(ValueError, match="--intencao"):
        ft.processar(entrada, config, bambu, intencao="turbo", executar=executor())
