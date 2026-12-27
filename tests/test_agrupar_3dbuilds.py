"""3MF do 3D Builds: slot pelo extrusor, cor por --cores.

As fixtures saíram do exportador do 3D Builds (27/12/2026): base 20 × 16 × 2,4 mm e, na de
duas cores, uma marca 10 × 6 × 1,2 mm em cima.
"""

import zipfile

import agrupar_3mf as ag
import pytest
from conftest import RAIZ
from test_agrupar_cli import _json, _rodar

FIXTURES = RAIZ / "tests" / "fixtures"
DUAS = FIXTURES / "3dbuilds_duas_cores.3mf"
UMA = FIXTURES / "3dbuilds_uma_cor.3mf"
LINHA = "in these filaments: 1 is #ffffff, 2 is #0a2989."


def _mudar(origem, destino, membro, velho, novo):
    """Copia a fixture trocando um trecho de um dos arquivos de dentro."""
    with zipfile.ZipFile(origem) as z, zipfile.ZipFile(destino, "w") as saida:
        for nome in z.namelist():
            dados = z.read(nome)
            if nome == membro:
                assert velho.encode() in dados
                dados = dados.replace(velho.encode(), novo.encode())
            saida.writestr(nome, dados)
    return destino


def test_um_objeto_por_extrusor_com_a_cor_informada(tmp_path):
    relatorio = ag.agrupar_por_slot(str(DUAS), str(tmp_path / "f.3mf"),
                                    cores=ag.cores_do_texto(LINHA))

    objetos = relatorio["objetos"]
    assert [(o["slot"], o["cor"]) for o in objetos] == [
        ("slot1", "#FFFFFFFF"), ("slot2", "#0A2989FF")]
    assert [o["volume_mm3"] for o in objetos] == pytest.approx([768.0, 72.0])
    assert relatorio["tudo_fechado"]


def test_uma_cor_usa_a_cor_do_arquivo(tmp_path):
    relatorio = ag.agrupar_por_slot(str(UMA), str(tmp_path / "f.3mf"))

    assert [(o["slot"], o["cor"]) for o in relatorio["objetos"]] == [("slot1", "#FFFFFFFF")]


def test_saida_passa_pela_leitura_do_contrato(tmp_path):
    final = tmp_path / "f.3mf"
    ag.agrupar_por_slot(str(DUAS), str(final), cores=ag.cores_do_texto(LINHA))

    assert not ag.eh_3dbuilds(final)
    slots, _ = ag.ler_slots_fusion(str(final), agrupado=True)
    assert [s["slot"] for s in slots] == ["slot1", "slot2"]


def test_multicor_sem_cores_pede_a_linha_do_exportador(tmp_path):
    with pytest.raises(ValueError, match="--cores"):
        ag.agrupar_por_slot(str(DUAS), str(tmp_path / "f.3mf"))


def test_cor_faltando_para_um_extrusor(tmp_path):
    with pytest.raises(ValueError, match="extrusor 2"):
        ag.agrupar_por_slot(str(DUAS), str(tmp_path / "f.3mf"), cores={1: "#FFFFFF"})


def test_extrusor_alem_dos_slots_da_impressora(tmp_path):
    with pytest.raises(ValueError, match="fora de 1 a 1"):
        ag.agrupar_por_slot(str(DUAS), str(tmp_path / "f.3mf"), max_slots=1,
                            cores=ag.cores_do_texto(LINHA))


def test_unidade_errada(tmp_path):
    ruim = _mudar(DUAS, tmp_path / "r.3mf", "3D/3dmodel.model",
                  'unit="millimeter"', 'unit="inch"')
    with pytest.raises(ValueError, match="millimeter"):
        ag.agrupar_por_slot(str(ruim), str(tmp_path / "f.3mf"))


def test_recusa_dtd_na_configuracao(tmp_path):
    ruim = _mudar(DUAS, tmp_path / "r.3mf", "Metadata/model_settings.config",
                  "<config>", "<!DOCTYPE config><config>")
    with pytest.raises(ValueError, match="DTD"):
        ag.agrupar_por_slot(str(ruim), str(tmp_path / "f.3mf"))


@pytest.mark.parametrize("texto", ["", "1=branco", "1=#ffffff,1=#000000"])
def test_cores_ilegiveis(texto):
    with pytest.raises(ValueError, match="cores"):
        ag.cores_do_texto(texto)


def test_cli_aceita_a_linha_do_exportador(tmp_path):
    processo = _rodar(DUAS, tmp_path / "f.3mf", "--cores", LINHA, "--slots", "4")

    assert processo.returncode == 0, processo.stdout
    assert [o["slot"] for o in _json(processo)["objetos"]] == ["slot1", "slot2"]


def test_cli_recusa_cores_em_3mf_de_outro_modelador(tmp_path):
    final = tmp_path / "f.3mf"
    ag.agrupar_por_slot(str(UMA), str(final))

    processo = _rodar(final, tmp_path / "g.3mf", "--cores", "1=#ffffff", "--slots", "4")

    assert processo.returncode == 2
    assert "3D Builds" in _json(processo)["erro"]
