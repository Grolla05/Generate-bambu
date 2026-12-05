"""Testa a leitura da impressora com um cliente falso, sem rede e sem A1."""

import json
import os
import sys
import threading
import time
from pathlib import Path

import config as cfg
import pytest
import status as st

# Capturas reais da A1 ficam fora do repositório público: trazem serial e rede.
RAIZ_FIXTURES = Path(os.environ.get("BAMBU_FIXTURES", "nao-definido"))
PUSHALL = {
    "print": {
        "gcode_state": "IDLE",
        "mc_percent": 0,
        "layer_num": 0,
        "nozzle_temper": 24.5,
        "bed_temper": 23,
        "print_error": 0,
        "ams": {
            "tray_now": "255",
            "tray_exist_bits": "7",
            "ams": [{"id": "0", "tray": [
                {"id": "0", "tray_type": "PLA", "tray_color": "E8B647FF"},
                {"id": "1", "tray_type": "PETG", "tray_color": "1A73E8FF"},
                {"id": "2", "tray_type": "PLA", "tray_color": "000000FF"},
                {"id": "3", "tray_type": "", "tray_color": "00000000"},
            ]}],
        },
    }
}


class ClienteFalso:
    """Imita o paho: conecta na hora e responde o pushall."""

    def __init__(self, recusar=False, carga=None):
        self.recusar = recusar
        self.carga = carga or PUSHALL
        self.publicados = []
        self.assinados = []
        self.on_connect = self.on_message = None

    def username_pw_set(self, usuario, codigo):
        self.credencial = (usuario, codigo)

    def tls_set(self, **_):
        pass

    def tls_insecure_set(self, _):
        pass

    def connect(self, host, porta, keepalive):
        self.destino = (host, porta)

    def loop_start(self):
        razao = type("R", (), {"is_failure": self.recusar, "__str__": lambda s: "negado abc123"})()
        self.on_connect(self, None, None, razao)

    def loop_stop(self):
        pass

    def disconnect(self):
        pass

    def subscribe(self, topico):
        self.assinados.append(topico)

    def publish(self, topico, carga):
        self.publicados.append((topico, json.loads(carga)))
        mensagem = type("M", (), {"payload": json.dumps(self.carga).encode()})()
        self.on_message(self, None, mensagem)


def test_le_estado_e_ams():
    cliente = ClienteFalso()

    r = st.ler("192.0.2.1", "SERIAL", "abc123", fabrica=lambda: cliente)

    assert r["fase"] == "IDLE" and r["ativa"] is False
    assert r["bandejas"][0] == {"slot": 1, "material": "PLA", "cor": "#E8B647",
                                "em_uso": False, "vazia": False}
    assert r["bandejas"][3]["vazia"] is True
    assert cliente.destino == ("192.0.2.1", 8883)
    assert cliente.credencial == ("bblp", "abc123")


def test_unico_comando_publicado_e_pushall():
    cliente = ClienteFalso()

    st.ler("192.0.2.1", "SERIAL", "abc123", fabrica=lambda: cliente)

    assert cliente.publicados == [("device/SERIAL/request", st.PUSHALL)]
    assert cliente.assinados == ["device/SERIAL/report"]


def test_script_nao_tem_comando_que_mexa_na_impressao():
    fonte = Path(st.__file__).read_text(encoding="utf-8")
    codigo = fonte.split('"""', 2)[2]

    for proibido in ("project_file", '"pause"', '"resume"', '"stop"', "ftplib", "gcode_line"):
        assert proibido not in codigo


def test_recusa_nao_vaza_o_codigo():
    with pytest.raises(st.ErroStatus) as erro:
        st.ler("192.0.2.1", "S", "abc123", fabrica=lambda: ClienteFalso(recusar=True))

    assert "abc123" not in str(erro.value)


def test_sem_resposta():
    class Mudo(ClienteFalso):
        def publish(self, topico, carga):
            pass

    with pytest.raises(st.ErroStatus, match="não respondeu"):
        st.ler("192.0.2.1", "S", "x", timeout=0.05, fabrica=Mudo)


def test_rede_fora():
    class SemRede(ClienteFalso):
        def connect(self, host, porta, keepalive):
            raise OSError("sem rota")

    with pytest.raises(st.ErroStatus, match="alcançar"):
        st.ler("192.0.2.1", "S", "x", fabrica=SemRede)


def test_paho_ausente(monkeypatch):
    monkeypatch.setitem(sys.modules, "paho.mqtt.client", None)
    monkeypatch.setitem(sys.modules, "paho", None)

    with pytest.raises(st.ErroStatus, match="pip install"):
        st._paho()


def test_delta_nao_apaga_as_bandejas():
    a = st.Acumulador()
    a.aplicar(PUSHALL)

    a.aplicar({"print": {"mc_percent": 40, "ams": {"tray_now": "1"}}})

    r = a.estado()
    assert r["percentual"] == 40
    assert len(r["bandejas"]) == 4
    assert r["bandejas"][1]["em_uso"] is True


def test_mensagem_sem_print_e_ignorada():
    a = st.Acumulador()

    a.aplicar({"info": {"command": "get_version"}})

    assert a.bruto == {}


def test_conferir_aponta_o_que_nao_bate():
    bandejas = st.Acumulador()
    bandejas.aplicar(PUSHALL)
    b = bandejas.estado()["bandejas"]
    slots = [
        {"slot": 1, "material": "PLA", "cor": "#E8B647"},
        {"slot": 2, "material": "PLA", "cor": "#1A73E8"},
        {"slot": 3, "material": "PLA", "cor": "#FFFFFF"},
        {"slot": 4, "material": "PLA", "cor": "#123456"},
    ]

    avisos = st.conferir_ams(b, slots)

    assert not any(a.startswith("slot1") for a in avisos)
    assert any(a.startswith("slot2") and "PETG" in a for a in avisos)
    assert any(a.startswith("slot3") and "cor" in a for a in avisos)
    assert any(a.startswith("slot4") and "vazia" in a for a in avisos)


def test_credenciais_dizem_o_que_falta():
    config = json.loads(json.dumps(cfg.PADRAO))

    with pytest.raises(st.ErroStatus, match="impressora.host.*access code"):
        st.credenciais(config, None)


@pytest.mark.skipif(not RAIZ_FIXTURES.is_dir(), reason="defina BAMBU_FIXTURES para rodar")
def test_formato_real_da_a1():
    a = st.Acumulador()
    a.aplicar(json.loads((RAIZ_FIXTURES / "bambu_pushall_ocioso.json").read_text("utf-8")))
    for linha in (RAIZ_FIXTURES / "bambu_deltas_imprimindo.jsonl").read_text("utf-8").splitlines():
        if linha.strip():
            a.aplicar(json.loads(linha))

    r = a.estado()

    assert r["fase"]
    assert r["bandejas"]


PUSHALL_SEM_AMS = {"print": {k: v for k, v in PUSHALL["print"].items() if k != "ams"}}


def test_sem_ams_responde_sem_esperar_o_timeout():
    cliente = ClienteFalso(carga=PUSHALL_SEM_AMS)
    inicio = time.monotonic()

    r = st.ler("192.0.2.1", "S", "x", timeout=5, espera_ams=0.05, fabrica=lambda: cliente)

    assert time.monotonic() - inicio < 2
    assert r["fase"] == "IDLE"
    assert r["bandejas"] == []
    assert r["ams"] is False


def test_com_ams_marca_ams_verdadeiro():
    r = st.ler("192.0.2.1", "S", "x", espera_ams=5, fabrica=ClienteFalso)

    assert r["ams"] is True
    assert len(r["bandejas"]) == 4


def test_acompanhar_avisa_a_fase_sem_ams():
    fases, avisou = [], threading.Event()

    def acompanhar(estado):
        fases.append(estado)
        avisou.set()

    parar = threading.Event()
    linha = threading.Thread(target=st.ler, daemon=True, args=("192.0.2.1", "S", "x"), kwargs={
        "acompanhar": acompanhar, "espera_ams": 0.05, "parar": parar,
        "fabrica": lambda: ClienteFalso(carga=PUSHALL_SEM_AMS),
    })
    linha.start()

    try:
        assert avisou.wait(2)
        assert [(f["fase"], f["ams"]) for f in fases] == [("IDLE", False)]
    finally:
        parar.set()
        linha.join(3)
    assert not linha.is_alive()


def test_conferir_sem_ams_da_um_aviso_so():
    slots = [{"slot": 1, "material": "PLA", "cor": "#E8B647"},
             {"slot": 2, "material": "PLA", "cor": "#1A73E8"}]

    assert st.conferir_ams([], slots) == ["sem AMS: confira o carretel externo à mão"]


class ClienteQueAnotaOFim(ClienteFalso):
    """Anota se o `finally` de `ler` desligou o loop e a conexão."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.parou = self.desconectou = 0

    def loop_stop(self):
        self.parou += 1

    def disconnect(self):
        self.desconectou += 1


def test_acompanhar_para_quando_parar_e_setado():
    cliente, fases = ClienteQueAnotaOFim(), []
    parar = threading.Event()
    threading.Timer(0.1, parar.set).start()
    inicio = time.monotonic()

    r = st.ler("192.0.2.1", "S", "x", acompanhar=fases.append, parar=parar,
               fabrica=lambda: cliente)

    assert time.monotonic() - inicio < 3
    assert r["fase"] == "IDLE" and len(r["bandejas"]) == 4
    assert [f["fase"] for f in fases] == ["IDLE"]
    assert (cliente.parou, cliente.desconectou) == (1, 1)


def test_ctrl_c_no_acompanhar_fecha_a_conexao():
    class Interrompido:
        """Imita o Ctrl+C chegando entre duas esperas de 1 s."""

        def __init__(self):
            self.chamadas = 0

        def wait(self, _timeout=None):
            self.chamadas += 1
            if self.chamadas >= 2:
                raise KeyboardInterrupt
            return False

    cliente, parar = ClienteQueAnotaOFim(), Interrompido()

    with pytest.raises(KeyboardInterrupt):
        st.ler("192.0.2.1", "S", "x", acompanhar=lambda _e: None, parar=parar,
               fabrica=lambda: cliente)

    assert parar.chamadas == 2
    assert (cliente.parou, cliente.desconectou) == (1, 1)
