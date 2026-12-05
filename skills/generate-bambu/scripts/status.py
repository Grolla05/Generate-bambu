"""Estado da impressora pela LAN. SÓ LEITURA.

    python status.py                      foto do estado e sai
    python status.py --acompanhar         fica ouvindo: fase, progresso, pausa, erro e fim
                     [--a-cada 5] [--notificar]
    python status.py --conferir <fatiado> compara os slots da peça com o que está no AMS
    python status.py --salvar             grava as bandejas em ams.json para o fatiar --ams

Conecta em 8883 com o usuário `bblp`, assina `device/<serial>/report` e pede o estado
completo (`pushall`) uma vez. É o único comando publicado: este script não sabe iniciar,
pausar nem cancelar impressão. Só rode com pedido do usuário.

Exige paho-mqtt (`pip install -r requirements-lan.txt`). O resto é stdlib. Protocolo
conferido numa A1 real com AMS Lite: a A1 só manda deltas em `print.*`, e o estado
completo vem na resposta ao `pushall`. Sem AMS (carretel externo) o bloco `ams` não vem:
o estado sai com `"ams": false` e `bandejas: []`.
"""

import argparse
import json
import ssl
import sys
import threading
import time
import zipfile
from xml.etree import ElementTree

import bambu_3mf
import config as cfg
import cores

PORTA = 8883
USUARIO = "bblp"
TIMEOUT_S = 15.0
# Sem AMS (carretel externo) o bloco `ams` nunca chega: espera só isso por ele.
ESPERA_AMS_S = 2.0
PUSHALL = {"pushing": {"sequence_id": "0", "command": "pushall", "version": 1, "push_target": 1}}
SLOTS_POR_UNIDADE = 4
NENHUMA = 255
FASES_ATIVAS = {"PREPARE", "RUNNING", "PAUSE"}
COR_NULA = "00000000"


# Acompanhamento: progresso a cada N% (ou camada nova), no máximo um a cada INTERVALO_S.
A_CADA_PCT = 5
INTERVALO_S = 30.0
EVENTOS_DE_AVISO = {"fim", "falha", "erro", "pausa"}


class ErroStatus(RuntimeError):
    """Sem como ler a impressora; a mensagem diz o que falta."""


def _inteiro(valor):
    try:
        return int(float(valor))
    except (TypeError, ValueError):
        return None


def _numero(valor):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _cor(valor):
    texto = str(valor or "").strip().upper()
    if not texto or texto == COR_NULA:
        return None
    try:
        return bambu_3mf.normalizar_hex(texto)
    except ValueError:
        return None


def _bits(valor):
    try:
        return int(str(valor), 16)
    except (TypeError, ValueError):
        return None


class Acumulador:
    """Junta os relatórios parciais num estado completo."""

    def __init__(self):
        self.bruto = {}

    def aplicar(self, mensagem):
        delta = mensagem.get("print")
        if not isinstance(delta, dict):
            return
        for chave, valor in delta.items():
            antigo = self.bruto.get(chave)
            if chave == "ams" and isinstance(antigo, dict) and isinstance(valor, dict):
                valor = {**antigo, **valor}  # `ams` parcial não apaga as bandejas
            self.bruto[chave] = valor

    def _bandejas(self):
        ams = self.bruto.get("ams")
        if not isinstance(ams, dict):
            return []
        existe = _bits(ams.get("tray_exist_bits"))
        ativa = _inteiro(ams.get("tray_now"))
        bandejas = []
        for unidade in ams.get("ams") or []:
            base = (_inteiro(unidade.get("id")) or 0) * SLOTS_POR_UNIDADE
            for tray in unidade.get("tray") or []:
                slot = base + (_inteiro(tray.get("id")) or 0)
                material = str(tray.get("tray_type") or "").strip()
                presente = existe is None or bool(existe >> slot & 1)
                vazia = not presente or not material
                bandejas.append({
                    "slot": slot + 1,
                    "material": material,
                    "cor": None if vazia and not material else _cor(tray.get("tray_color")),
                    "em_uso": slot == ativa and ativa != NENHUMA,
                    "vazia": vazia,
                })
        return bandejas

    def estado(self):
        b = self.bruto
        return {
            "fase": b.get("gcode_state"),
            "ativa": b.get("gcode_state") in FASES_ATIVAS,
            "percentual": _inteiro(b.get("mc_percent")),
            "camada": _inteiro(b.get("layer_num")),
            "camadas_total": _inteiro(b.get("total_layer_num")),
            "restante_min": _inteiro(b.get("mc_remaining_time")),
            "tarefa": str(b.get("subtask_name") or ""),
            "erro": _inteiro(b.get("print_error")) or 0,
            "bico": _numero(b.get("nozzle_temper")),
            "mesa": _numero(b.get("bed_temper")),
            "ams": isinstance(b.get("ams"), dict),
            "bandejas": self._bandejas(),
        }


class Acompanhamento:
    """Transforma estados sucessivos em eventos, sem MQTT: dá para testar com estados soltos.

    Eventos: "fase" (mudou), "progresso" (a cada `a_cada` %, ou camada nova, respeitando
    `intervalo_s`), "pausa", "erro" (print_error novo e diferente de 0), "fim" (FINISH) e
    "falha" (FAILED). Cada um leva fase, percentual, camada, camadas_total, restante_min,
    tarefa e erro.
    """

    CAMPOS = ("fase", "percentual", "camada", "camadas_total", "restante_min", "tarefa",
              "erro", "ams")

    def __init__(self, a_cada=A_CADA_PCT, intervalo_s=INTERVALO_S, relogio=time.monotonic):
        self.a_cada, self.intervalo_s, self.relogio = a_cada, intervalo_s, relogio
        self.fase = self.erro = None
        self.pct = self.camada = None
        self.ultimo = None

    def _evento(self, tipo, estado):
        return {"evento": tipo, **{k: estado.get(k) for k in self.CAMPOS}}

    def eventos(self, estado):
        saida, agora = [], self.relogio()
        fase, erro = estado.get("fase"), estado.get("erro") or 0
        if fase != self.fase:
            saida.append(self._evento("fase", estado))
            extra = {"PAUSE": "pausa", "FINISH": "fim", "FAILED": "falha"}.get(fase)
            if extra and self.fase is not None:
                saida.append(self._evento(extra, estado))
            self.fase, self.ultimo = fase, agora
            self.pct, self.camada = estado.get("percentual"), estado.get("camada")
        elif fase == "RUNNING":
            pct, camada = estado.get("percentual"), estado.get("camada")
            andou = ((pct is not None and (self.pct is None or pct >= self.pct + self.a_cada))
                     or (camada is not None and (self.camada is None or camada > self.camada)))
            if andou and agora - self.ultimo >= self.intervalo_s:
                saida.append(self._evento("progresso", estado))
                self.pct, self.camada, self.ultimo = pct, camada, agora
        if erro and erro != self.erro:
            saida.append(self._evento("erro", estado))
        self.erro = erro
        return saida


def conferir_ams(bandejas, slots):
    """Avisos do que não bate. slots: [{"slot": 1, "material": "PLA", "cor": "#RRGGBB"}]."""
    if not bandejas:
        return ["sem AMS: confira o carretel externo à mão"]
    por_slot = {b["slot"]: b for b in bandejas}
    avisos = []
    for s in slots:
        bandeja = por_slot.get(s["slot"])
        if bandeja is None or bandeja["vazia"]:
            avisos.append(f"slot{s['slot']}: bandeja vazia; a peça pede {s['material']} {s['cor']}")
            continue
        if bandeja["material"].casefold() != s["material"].casefold():
            avisos.append(f"slot{s['slot']}: {bandeja['material']} na bandeja; "
                          f"a peça pede {s['material']}")
        diferenca = cores.distancia(bandeja["cor"], s["cor"]) if bandeja["cor"] else 0
        if diferenca > cores.DELTA_E_DIFERENTE:
            avisos.append(f"slot{s['slot']}: cor {bandeja['cor']} na bandeja; "
                          f"a peça pede {s['cor']} (ΔE {diferenca:.0f})")
    return avisos


def slots_do_fatiado(caminho):
    """Lê as partes `slotN` e as cores. O filamento i do projeto é a parte de extruder i."""
    resumo = bambu_3mf.ler_3mf(caminho)
    if not resumo.fatiado:
        raise ErroStatus(f"{caminho} não está fatiado.")
    with zipfile.ZipFile(caminho) as z:
        ajustes = z.read("Metadata/model_settings.config").decode("utf-8", "replace")
    if "<!DOCTYPE" in ajustes or "<!ENTITY" in ajustes:
        raise ErroStatus("model_settings do 3mf com DTD/entidades não é aceito.")
    por_extruder = {}
    for parte in ElementTree.fromstring(ajustes).iter("part"):
        meta = {m.get("key"): m.get("value") for m in parte.findall("metadata")}
        if meta.get("extruder") and (meta.get("name") or "").startswith("slot"):
            por_extruder[int(meta["extruder"])] = int(meta["name"][4:])
    return [{"slot": por_extruder.get(f.slot, f.slot), "material": f.material, "cor": f.cor_hex}
            for f in resumo.filamentos]


def _paho():
    try:
        import paho.mqtt.client as mqtt
        from paho.mqtt.enums import CallbackAPIVersion
    except ImportError as erro:
        raise ErroStatus("Falta o paho-mqtt: pip install -r requirements-lan.txt") from erro
    return mqtt.Client(CallbackAPIVersion.VERSION2)


def credenciais(config, codigo):
    faltam = [n for n, v in (("impressora.host", config["impressora"]["host"]),
                             ("impressora.serial", config["impressora"]["serial"]),
                             ("access code", codigo)) if not v]
    if faltam:
        raise ErroStatus("Falta configurar: " + ", ".join(faltam))
    return config["impressora"]["host"], config["impressora"]["serial"], codigo


def ler(host, serial, codigo, *, acompanhar=None, timeout=TIMEOUT_S, espera_ams=ESPERA_AMS_S,
        fabrica=_paho, parar=None, acompanhamento=None):
    """Conecta, pede o estado e devolve. Com `acompanhar`, chama-o com cada evento.

    Os eventos vêm de `acompanhamento` (um `Acompanhamento`; se None, cria um com os
    valores padrão): mudança de fase, progresso, pausa, erro e fim.

    O estado fica pronto com o `gcode_state`. Se o `ams` não veio junto, espera mais
    `espera_ams` por ele: impressora sem AMS nunca manda o bloco.

    Com `acompanhar`, só volta quando `parar` (um `threading.Event`; se None, cria um) é
    setado ou com Ctrl+C. A espera é em pedaços de 1 s: no Windows uma espera sem timeout
    não deixa o KeyboardInterrupt passar, e a conexão ficaria aberta.
    """
    if parar is None:
        parar = threading.Event()
    acumulador = Acumulador()
    pronto, recusado = threading.Event(), {}
    if acompanhamento is None:
        acompanhamento = Acompanhamento()
    trava = threading.Lock()
    espera = {}
    relatorio = f"device/{serial}/report"
    pedido = f"device/{serial}/request"

    def ao_conectar(cliente, _dados, _flags, razao, _props=None):
        if razao.is_failure:
            recusado["motivo"] = str(razao).replace(codigo, "***")
            pronto.set()
            return
        cliente.subscribe(relatorio)
        cliente.publish(pedido, json.dumps(PUSHALL))

    def ao_receber(_cliente, _dados, mensagem):
        try:
            conteudo = json.loads(mensagem.payload)
        except (ValueError, UnicodeDecodeError):
            return
        if not isinstance(conteudo, dict):
            return
        with trava:
            acumulador.aplicar(conteudo)
            if not acumulador.bruto.get("gcode_state"):
                return
            if acumulador.bruto.get("ams") or pronto.is_set():
                ficar_pronto()
            elif "timer" not in espera:
                espera["timer"] = threading.Timer(espera_ams, ao_fim_da_espera)
                espera["timer"].daemon = True
                espera["timer"].start()

    def ao_fim_da_espera():
        with trava:
            ficar_pronto()

    def ficar_pronto():
        """Chamado com a trava: marca pronto e passa adiante os eventos novos."""
        if "timer" in espera:
            espera["timer"].cancel()
        pronto.set()
        if acompanhar:
            for evento in acompanhamento.eventos(acumulador.estado()):
                acompanhar(evento)

    cliente = fabrica()
    cliente.username_pw_set(USUARIO, codigo)
    # A1 usa CA própria da Bambu: não há o que verificar, e o tráfego é da LAN.
    cliente.tls_set(cert_reqs=ssl.CERT_NONE)
    cliente.tls_insecure_set(True)
    cliente.on_connect = ao_conectar
    cliente.on_message = ao_receber
    try:
        cliente.connect(host, PORTA, keepalive=30)
    except OSError as erro:
        raise ErroStatus(f"Não foi possível alcançar a impressora em {host}.") from erro
    cliente.loop_start()
    try:
        if not pronto.wait(timeout):
            raise ErroStatus("A impressora não respondeu a tempo. Confira IP, serial e código.")
        if recusado:
            raise ErroStatus(f"A impressora recusou a conexão: {recusado['motivo']}")
        if acompanhar:
            while not parar.wait(1):  # até `parar` ou Ctrl+C
                pass
        with trava:
            return acumulador.estado()
    finally:
        if "timer" in espera:
            espera["timer"].cancel()
        cliente.loop_stop()
        cliente.disconnect()


def _ao_evento(config, notificar):
    """Imprime cada evento; com `notificar`, avisa fim, falha, pausa e erro."""
    def ao_evento(evento):
        if notificar and evento["evento"] in EVENTOS_DE_AVISO:
            import notificar as aviso

            evento = {**evento, "notificado": aviso.avisar(evento, config)}
        cfg.imprimir_json(evento)
    return ao_evento


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--acompanhar", action="store_true")
    parser.add_argument("--a-cada", type=int, default=A_CADA_PCT, metavar="PCT",
                        help="com --acompanhar: progresso a cada PCT %% (padrão 5)")
    parser.add_argument("--notificar", action="store_true",
                        help="com --acompanhar: toast (e Telegram, se configurado) no fim, "
                             "em pausa e em erro")
    parser.add_argument("--conferir", metavar="FATIADO")
    parser.add_argument("--salvar", action="store_true",
                        help="grava as bandejas em ams.json, ao lado da configuração")
    args = parser.parse_args(argv)

    try:
        config = cfg.carregar()
        host, serial, codigo = credenciais(config, cfg.access_code())
        slots = slots_do_fatiado(args.conferir) if args.conferir else None
        acompanhar = _ao_evento(config, args.notificar) if args.acompanhar else None
        estado = ler(host, serial, codigo, acompanhar=acompanhar,
                     acompanhamento=Acompanhamento(a_cada=max(1, args.a_cada)))
    except KeyboardInterrupt:
        return 0
    except (ErroStatus, ValueError, OSError) as erro:
        cfg.imprimir_json({"erro": str(erro)})
        return 2
    if slots is not None:
        estado["avisos"] = conferir_ams(estado["bandejas"], slots)
    if args.salvar:
        destino = cores.caminho_ams(cfg.caminho_config())
        try:
            cores.gravar_ams(estado["bandejas"], destino, cfg.gravar_json)
            estado["salvo"] = str(destino)
        except OSError as erro:
            estado.setdefault("avisos", []).append(f"ams.json não gravado: {erro}")
    cfg.imprimir_json(estado)
    return 0


if __name__ == "__main__":
    sys.exit(main())
