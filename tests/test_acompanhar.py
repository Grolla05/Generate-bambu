"""Acompanhamento da impressão e notificação, sem impressora e sem toast de verdade."""

import io
import json
import subprocess

import notificar as nt
import pytest
import status as st


class Relogio:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def _estado(fase, pct=None, camada=None, erro=0, total=100):
    return {"fase": fase, "percentual": pct, "camada": camada, "camadas_total": total,
            "restante_min": 10, "tarefa": "chaveiro", "erro": erro, "ams": True}


def _tipos(eventos):
    return [e["evento"] for e in eventos]


def test_impressao_inteira_vira_eventos_na_ordem():
    relogio = Relogio()
    a = st.Acompanhamento(a_cada=10, intervalo_s=30, relogio=relogio)
    saida = []
    for t, estado in [
        (0, _estado("IDLE")),
        (1, _estado("PREPARE", 0, 0)),
        (2, _estado("RUNNING", 0, 1)),
        (40, _estado("RUNNING", 5, 1)),     # menos de 10% e mesma camada: nada
        (80, _estado("RUNNING", 12, 1)),    # 10% a mais: progresso
        (85, _estado("RUNNING", 30, 9)),    # andou, mas antes de 30 s: nada
        (200, _estado("RUNNING", 30, 10)),  # camada nova: progresso
        (300, _estado("FINISH", 100, 100)),
    ]:
        relogio.t = t
        saida += a.eventos(estado)

    assert _tipos(saida) == ["fase", "fase", "fase", "progresso", "progresso", "fase", "fim"]
    progresso = [e for e in saida if e["evento"] == "progresso"]
    assert [e["percentual"] for e in progresso] == [12, 30]
    assert saida[-1]["tarefa"] == "chaveiro" and saida[-1]["camadas_total"] == 100


def test_pausa_falha_e_erro():
    a = st.Acompanhamento(relogio=Relogio())
    a.eventos(_estado("RUNNING", 40, 20))

    assert _tipos(a.eventos(_estado("PAUSE", 40, 20))) == ["fase", "pausa"]
    assert _tipos(a.eventos(_estado("PAUSE", 40, 20, erro=50348044))) == ["erro"]
    assert a.eventos(_estado("PAUSE", 40, 20, erro=50348044)) == []  # mesmo erro: uma vez
    assert _tipos(a.eventos(_estado("FAILED", 40, 20))) == ["fase", "falha"]


def test_primeiro_estado_nao_dispara_fim():
    """Abrir o acompanhamento com a impressora já em FINISH não é um fim novo."""
    a = st.Acompanhamento(relogio=Relogio())

    assert _tipos(a.eventos(_estado("FINISH", 100))) == ["fase"]


def test_mensagem_do_evento():
    evento = {"evento": "pausa", **_estado("PAUSE", 40, 20)}

    titulo, texto = nt.mensagem(evento)

    assert titulo == "Impressão pausada"
    assert "chaveiro" in texto and "40%" in texto and "20/100" in texto
    assert "filamento" in texto


def test_toast_so_no_windows_e_texto_fora_do_script():
    chamadas = []

    def executar(comando, **kwargs):
        chamadas.append((comando, kwargs))
        return subprocess.CompletedProcess(comando, 0)

    assert nt.toast("a", "b", executar=executar, sistema="linux") is False
    assert chamadas == []
    assert nt.toast("Fim <&>", 'peça "x"', executar=executar, sistema="win32") is True
    comando, kwargs = chamadas[0]
    assert comando[0] == "powershell" and "peça" not in comando[-1]
    assert "Fim &lt;&amp;&gt;" in kwargs["env"]["GB_TOAST_XML"]
    assert "&quot;x&quot;" in kwargs["env"]["GB_TOAST_XML"]


def test_toast_falhando_devolve_false():
    def quebra(*_a, **_k):
        raise OSError("sem powershell")

    assert nt.toast("a", "b", executar=quebra, sistema="win32") is False


class Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def test_telegram_so_com_chat_e_token():
    pedidos = []

    def abrir(pedido, timeout):
        pedidos.append(pedido)
        return Resposta(json.dumps({"ok": True}).encode())

    def executar(comando, **_):
        return subprocess.CompletedProcess(comando, 0)

    evento = {"evento": "fim", **_estado("FINISH", 100, 100)}
    sem = nt.avisar(evento, {"notificacao": {"telegram_chat_id": None}}, executar=executar,
                    abrir=abrir, sistema="win32", ambiente={nt.VARIAVEL_TOKEN: "t"})
    com = nt.avisar(evento, {"notificacao": {"telegram_chat_id": "42"}}, executar=executar,
                    abrir=abrir, sistema="win32", ambiente={nt.VARIAVEL_TOKEN: "t0k"})

    assert sem == {"toast": True, "telegram": None}
    assert com == {"toast": True, "telegram": True}
    assert len(pedidos) == 1 and "bott0k/sendMessage" in pedidos[0].full_url
    assert b"chat_id=42" in pedidos[0].data


def test_telegram_fora_do_ar_nao_quebra():
    def abrir(*_a, **_k):
        raise OSError("sem rede")

    assert nt.telegram("t", "1", "oi", abrir=abrir) is False


@pytest.mark.parametrize("notificar, tipo, avisa", [
    (True, "fim", True), (True, "progresso", False), (False, "fim", False),
])
def test_callback_do_main_so_avisa_o_que_importa(monkeypatch, capsys, notificar, tipo, avisa):
    avisos = []
    monkeypatch.setattr(nt, "avisar", lambda evento, config: avisos.append(evento) or {})

    st._ao_evento({}, notificar)({"evento": tipo, **_estado("FINISH", 100)})

    assert bool(avisos) is avisa
    assert json.loads(capsys.readouterr().out)["evento"] == tipo
