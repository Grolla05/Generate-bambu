"""Avisa o usuário que a impressão terminou, parou ou deu erro. Só avisa: não comanda nada.

Toast do Windows pelo PowerShell (sem dependência nova; em outro sistema não faz nada) e,
opcional, mensagem no Telegram. O Telegram só liga com `notificacao.telegram_chat_id` na
configuração e o token na variável de ambiente GENERATE_BAMBU_TELEGRAM_TOKEN: segredo
não vai para o config.json. Stdlib pura.
"""

import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

VARIAVEL_TOKEN = "GENERATE_BAMBU_TELEGRAM_TOKEN"
_SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# AppUserModelID do próprio PowerShell: dispensa registrar um app para o toast aparecer.
_APP_ID = "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe"
_WR = ", ContentType = WindowsRuntime]"
_SCRIPT_TOAST = "\n".join([
    "$ErrorActionPreference = 'Stop'",
    "$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications" + _WR,
    "$null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument" + _WR,
    "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument",
    "$xml.LoadXml($env:GB_TOAST_XML)",
    "$toast = New-Object Windows.UI.Notifications.ToastNotification $xml",
    "$notificador = [Windows.UI.Notifications.ToastNotificationManager]::"
    "CreateToastNotifier($env:GB_TOAST_APP)",
    "$notificador.Show($toast)",
])


def _escapar(texto):
    return (str(texto).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def toast(titulo, texto, *, executar=subprocess.run, sistema=None):
    """Mostra um toast no Windows. Devolve True se o PowerShell aceitou."""
    if (sistema or sys.platform) != "win32":
        return False
    xml = ("<toast><visual><binding template=\"ToastGeneric\">"
           f"<text>{_escapar(titulo)}</text><text>{_escapar(texto)}</text>"
           "</binding></visual></toast>")
    # O texto vai por variável de ambiente, nunca colado no script: nada vira código.
    ambiente = {**os.environ, "GB_TOAST_XML": xml, "GB_TOAST_APP": _APP_ID}
    try:
        processo = executar(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT_TOAST],
            env=ambiente, capture_output=True, timeout=20, check=False,
            creationflags=_SEM_JANELA,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return processo.returncode == 0


def telegram(token, chat_id, texto, *, abrir=urllib.request.urlopen):
    """Manda `texto` para o chat. Devolve True se a API respondeu ok."""
    dados = urllib.parse.urlencode({"chat_id": chat_id, "text": texto}).encode()
    pedido = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=dados, method="POST"
    )
    try:
        with abrir(pedido, timeout=15) as resposta:
            return bool(json.loads(resposta.read()).get("ok"))
    except (OSError, ValueError):
        return False


TITULOS = {
    "fim": "Impressão terminou",
    "falha": "Impressão falhou",
    "erro": "Erro na impressora",
    "pausa": "Impressão pausada",
}


def mensagem(evento):
    """(título, texto) de um evento do acompanhamento."""
    titulo = TITULOS.get(evento["evento"], "Impressora")
    partes = [evento.get("tarefa") or "peça"]
    if evento.get("percentual") is not None:
        partes.append(f"{evento['percentual']}%")
    if evento.get("camadas_total"):
        partes.append(f"camada {evento.get('camada')}/{evento['camadas_total']}")
    if evento.get("erro"):
        partes.append(f"erro {evento['erro']}")
    if evento["evento"] == "pausa":
        partes.append("confira filamento ou troca de cor")
    return titulo, " · ".join(str(p) for p in partes)


def avisar(evento, config, *, executar=subprocess.run, abrir=urllib.request.urlopen,
           sistema=None, ambiente=None):
    """Toast e, se configurado, Telegram. Devolve {"toast": bool, "telegram": bool|None}."""
    titulo, texto = mensagem(evento)
    resultado = {"toast": toast(titulo, texto, executar=executar, sistema=sistema),
                 "telegram": None}
    chat = (config.get("notificacao") or {}).get("telegram_chat_id")
    token = (ambiente if ambiente is not None else os.environ).get(VARIAVEL_TOKEN)
    if chat and token:
        resultado["telegram"] = telegram(token, chat, f"{titulo}: {texto}", abrir=abrir)
    return resultado
