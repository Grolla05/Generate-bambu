"""ΔE2000 e mapeamento dos slots no AMS, sem impressora."""

import json
from datetime import datetime, timedelta, timezone

import cores
import pytest


@pytest.mark.parametrize(
    "lab1, lab2, esperado",
    [  # pares de Sharma, Wu e Dalal (2005), referência do CIEDE2000
        ((50, 2.6772, -79.7751), (50, 0, -82.7485), 2.0425),
        ((50, -1.3802, -84.2814), (50, 0, -82.7485), 1.0),
        ((50, 2.5, 0), (73, 25, -18), 27.1492),
        ((50, 0, 0), (50, -1, 2), 2.3669),
        ((2.0776, 0.0795, -1.135), (0.9033, -0.0636, -0.5514), 0.9082),
    ],
)
def test_delta_e_bate_com_a_referencia(lab1, lab2, esperado):
    assert cores.delta_e(lab1, lab2) == pytest.approx(esperado, abs=1e-4)


def test_mesma_cor_e_zero_e_branco_preto_e_longe():
    assert cores.distancia("#E8B647", "#e8b647ff") == pytest.approx(0, abs=1e-9)
    assert cores.distancia("#FFFFFF", "#000000") == pytest.approx(100, abs=0.1)


def _bandeja(slot, cor, material="PLA", vazia=False):
    return {"slot": slot, "cor": cor, "material": material, "em_uso": False, "vazia": vazia}


def test_mapeia_cada_slot_na_bandeja_mais_parecida():
    bandejas = [_bandeja(1, "#1A73E8"), _bandeja(2, "#000000"), _bandeja(3, "#E9B548")]
    slots = [{"slot": "slot1", "cor": "#E8B647"}, {"slot": "slot2", "cor": "#1B74E9"}]

    r = cores.mapear(slots, bandejas)

    assert r["mapa"] == {"slot1": 3, "slot2": 1}
    assert r["faltando"] == []
    assert r["delta_e"]["slot1"] < 2


def test_cor_que_nao_tem_no_ams_diz_onde_colocar():
    bandejas = [_bandeja(1, "#FFFFFF"), _bandeja(2, "#000000"), _bandeja(3, None, vazia=True)]
    slots = [{"slot": "slot1", "cor": "#FFFFFF"}, {"slot": "slot2", "cor": "#FF0000"}]

    r = cores.mapear(slots, bandejas)

    assert r["mapa"]["slot1"] == 1
    assert r["faltando"] == [{"slot": "slot2", "cor": "#FF0000", "material": None,
                              "colocar_na_bandeja": 2}]


def test_material_errado_nao_casa_mesmo_com_a_cor_igual():
    bandejas = [_bandeja(1, "#FF0000", "PETG"), _bandeja(2, "#EE1111", "PLA")]
    slots = [{"slot": "slot1", "cor": "#FF0000", "material": "PLA"}]

    assert cores.mapear(slots, bandejas)["mapa"] == {"slot1": 2}


def test_mais_slots_que_carreteis_usa_bandeja_livre():
    bandejas = [_bandeja(1, "#FFFFFF"), _bandeja(2, None, vazia=True)]
    slots = [{"slot": "slot1", "cor": "#FFFFFF"}, {"slot": "slot2", "cor": "#00FF00"}]

    r = cores.mapear(slots, bandejas)

    assert r["mapa"] == {"slot1": 1, "slot2": 2}
    assert r["faltando"][0]["colocar_na_bandeja"] == 2


def test_foto_do_ams_grava_e_le_com_idade(tmp_path):
    destino = tmp_path / "ams.json"

    def gravar(caminho, dados):
        caminho.write_text(json.dumps(dados), encoding="utf-8")

    cores.gravar_ams([_bandeja(1, "#FFFFFF")], destino, gravar)
    depois = datetime.now(timezone.utc) + timedelta(hours=2)
    bandejas, idade = cores.ler_ams(destino, agora=depois)

    assert bandejas[0]["cor"] == "#FFFFFF"
    assert idade == pytest.approx(7200, abs=5)


def test_catalogo_da_nome_ao_carretel(tmp_path):
    (tmp_path / "cores.json").write_text(json.dumps([
        {"nome": "Jade White", "material": "PLA", "cor": "#FFFFFF"},
        {"nome": "Sunflower Yellow", "material": "PLA", "cor": "#FEC600"},
        "lixo",
    ]), encoding="utf-8")

    catalogo = cores.ler_catalogo(tmp_path / "config.json")

    assert len(catalogo) == 2
    assert cores.nome_no_catalogo("#FDC500", "PLA", catalogo) == "Sunflower Yellow"
    assert cores.nome_no_catalogo("#0000FF", "PLA", catalogo) is None
    assert cores.ler_catalogo(tmp_path / "outro" / "config.json") == []


# --- Catálogo de filamentos (Q-A6): escolher pelo nome e snap de hex livre ---


def test_hex_normalizado_e_hex_invalido_recusado():
    assert cores.normalizar_hex("e8b647") == "#E8B647"
    assert cores.normalizar_hex(" #e8b647ff ") == "#E8B647"
    for ruim in ("#12345", "azul", "#GGGGGG", None):
        with pytest.raises(ValueError):
            cores.normalizar_hex(ruim)


def test_catalogo_padrao_tem_nomes_unicos_e_hex_valido():
    nomes = [c["nome"].casefold() for c in cores.CATALOGO_PADRAO]
    assert len(nomes) == len(set(nomes)) >= 10
    for c in cores.CATALOGO_PADRAO:
        assert cores.normalizar_hex(c["cor"]) == c["cor"]
        assert c["material"] == "PLA"


def test_escolhe_pelo_nome_sem_ligar_para_maiuscula_nem_material_na_frente():
    catalogo = cores.CATALOGO_PADRAO

    assert cores.por_nome("Jade White", catalogo)["cor"] == "#FFFFFF"
    assert cores.por_nome("  jade   WHITE ", catalogo)["cor"] == "#FFFFFF"
    assert cores.por_nome("PLA Black", catalogo)["cor"] == "#000000"
    assert cores.por_nome("Black", catalogo, material="PETG") is None
    assert cores.por_nome("Verde Limão", catalogo) is None
    assert "Black" in cores.nomes_parecidos("Blak", catalogo)


def test_por_nome_devolve_copia_que_nao_mexe_no_catalogo():
    achado = cores.por_nome("Black", cores.CATALOGO_PADRAO)
    achado["cor"] = "#123456"
    assert cores.por_nome("Black", cores.CATALOGO_PADRAO)["cor"] == "#000000"


def test_snap_de_hex_livre_para_o_filamento_mais_perto():
    catalogo = [
        {"nome": "Jade White", "material": "PLA", "cor": "#FFFFFF"},
        {"nome": "Sunflower Yellow", "material": "PLA", "cor": "#FEC600"},
        {"nome": "Black", "material": "PETG", "cor": "#000000"},
    ]

    perto = cores.mais_proximo("#fdc500", catalogo)

    assert perto["nome"] == "Sunflower Yellow"
    assert perto["cor"] == "#FEC600"
    assert perto["delta_e"] < cores.DELTA_E_MESMA
    assert perto["no_catalogo"] is True
    longe = cores.mais_proximo("#2d6a4f", catalogo, material="PLA")
    assert longe["nome"] in {"Jade White", "Sunflower Yellow"}
    assert longe["no_catalogo"] is False
    assert longe["delta_e"] > cores.DELTA_E_DIFERENTE
    assert cores.mais_proximo("#000000", catalogo, material="TPU") is None


def test_snap_no_catalogo_padrao_acha_o_filamento_exato():
    for filamento in cores.CATALOGO_PADRAO:
        perto = cores.mais_proximo(filamento["cor"].lower(), cores.CATALOGO_PADRAO)
        assert perto["nome"] == filamento["nome"]
        assert perto["delta_e"] == 0


def test_cor_fora_do_catalogo_vira_aviso_com_a_sugestao():
    r = cores.conferir_cores(["#FFFFFF", "#e8b647"], cores.CATALOGO_PADRAO)

    assert "aviso" not in r[0]
    assert r[0]["filamento"]["nome"] == "Jade White"
    assert r[1]["pedida"] == "#E8B647"
    assert r[1]["aviso"].startswith("#E8B647 não é cor de filamento do catálogo")
    assert r[1]["filamento"]["nome"] in r[1]["aviso"]


def test_sem_cores_json_vale_o_padrao(tmp_path):
    filamentos, origem, aviso = cores.catalogo(tmp_path / "config.json")

    assert origem == "padrao" and aviso is None
    assert filamentos == cores.CATALOGO_PADRAO
    filamentos[0]["nome"] = "mexido"
    assert cores.CATALOGO_PADRAO[0]["nome"] == "Jade White"


def test_cores_json_do_usuario_vence_e_avisa_item_ruim(tmp_path):
    (tmp_path / "cores.json").write_text(json.dumps([
        {"nome": "Verde Floresta", "material": "PLA Matte", "cor": "2d6a4f"},
        {"nome": "Sem cor", "material": "PLA"},
        {"nome": "Hex ruim", "material": "PLA", "cor": "#XYZ"},
    ]), encoding="utf-8")

    filamentos, origem, aviso = cores.catalogo(tmp_path / "config.json")

    assert origem == "usuario"
    assert filamentos == [{"nome": "Verde Floresta", "material": "PLA Matte", "cor": "#2D6A4F"}]
    assert aviso.startswith("2 item(ns)")
    assert cores.mais_proximo("#2d6a4f", filamentos)["no_catalogo"] is True


@pytest.mark.parametrize("conteudo", ["{nao e json", '{"nome": "x"}', '[{"nome": "x"}]'])
def test_cores_json_ilegivel_cai_no_padrao_com_aviso(tmp_path, conteudo):
    (tmp_path / "cores.json").write_text(conteudo, encoding="utf-8")

    filamentos, origem, aviso = cores.catalogo(tmp_path / "config.json")

    assert origem == "padrao"
    assert filamentos == cores.CATALOGO_PADRAO
    assert "ignorado" in aviso


def _rodar(capsys, *args):
    codigo = cores.main(list(args))
    return codigo, json.loads(capsys.readouterr().out)


@pytest.fixture
def config_tmp(tmp_path, monkeypatch):
    monkeypatch.setenv("GENERATE_BAMBU_CONFIG", str(tmp_path / "config.json"))
    return tmp_path


def test_cli_lista_e_escolhe_pelo_nome(config_tmp, capsys):
    codigo, saida = _rodar(capsys, "listar")
    assert codigo == 0 and saida["origem"] == "padrao"
    assert len(saida["filamentos"]) == len(cores.CATALOGO_PADRAO)

    codigo, saida = _rodar(capsys, "nome", "Jade White", "Blak")
    assert codigo == 2
    assert saida["filamentos"][0]["cor"] == "#FFFFFF"
    assert saida["nao_encontrados"][0]["nome"] == "Blak"
    assert "Black" in saida["nao_encontrados"][0]["parecidos"]


def test_cli_snap_e_hex_invalido(config_tmp, capsys):
    codigo, saida = _rodar(capsys, "snap", "#e8b647", "--material", "PLA")
    assert codigo == 0
    assert saida["cores"][0]["filamento"]["nome"]
    assert "aviso" in saida["cores"][0]

    codigo, saida = _rodar(capsys, "snap", "azul")
    assert codigo == 2 and "cor inválida" in saida["erro"]


def test_cli_iniciar_grava_o_padrao_sem_sobrescrever(config_tmp, capsys):
    codigo, saida = _rodar(capsys, "iniciar")
    assert codigo == 0
    gravado = json.loads((config_tmp / "cores.json").read_text(encoding="utf-8"))
    assert gravado == cores.CATALOGO_PADRAO

    codigo, saida = _rodar(capsys, "iniciar")
    assert codigo == 2 and "--forcar" in saida["erro"]

    (config_tmp / "cores.json").write_text(json.dumps(
        [{"nome": "Meu Azul", "material": "PLA", "cor": "#1A73E8"}]), encoding="utf-8")
    codigo, saida = _rodar(capsys, "snap", "#1b74e9")
    assert saida["origem"] == "usuario"
    assert saida["cores"][0]["filamento"]["nome"] == "Meu Azul"
