"""Fatia um .3mf da skill pelo CLI do Bambu Studio, sem interface e sem clique.

    python fatiar.py <peca>.3mf [--copias N [--maximo]] [--ams]
                     [--materiais slot1=PLA,slot2=PETG] [--intencao rapido] [--sem-ajustes]
                     [--abrir] [--modelador fusion] [--documento "Nome"]

Grava em <pasta da peça>/_fatiados/<peca>/<peca>.gcode.3mf e devolve JSON com tempo,
gramas, camadas e dimensões, da placa e por unidade quando há cópias. Anota a peça no
registro local. --abrir mostra o resultado no Bambu Studio. --ams põe cada slot no
filamento da bandeja de cor mais parecida, pela foto que `status.py --salvar` gravou
(este script continua sem falar com a impressora). --materiais escolhe o filamento de
cada slot (PLA, PLA Matte, PLA Silk, PETG, TPU ou o nome completo de um perfil); slot sem
material usa o filamento padrão.

Boas práticas: --intencao (padrao, detalhe, rapido, resistente) escolhe perfil e ajustes,
e a geometria da peça liga brim, aceleração menor ou suporte quando precisa (ver
boas_praticas.py). --sem-ajustes fatia só com o perfil configurado, como antes.

ESTE SCRIPT NÃO IMPRIME. Não fala com a impressora: quem manda imprimir é o usuário, no
botão Print plate.

Códigos de saída: 0 ok, 2 entrada inválida, 3 fatiador recusou, 4 fatiador ausente.

Outros fatiadores (`slicer.nome` na configuração): orca usa este mesmo fluxo com o exe do
OrcaSlicer; prusa e cura saem em G-code pelo scripts/slicers/gcode.py.

Validado no Bambu Studio 02.08.03.66. O CLI grava `result.json` (`return_code`,
`error_string`) no diretório de saída.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "helpers"))

import bambu_3mf  # noqa: E402
import boas_praticas  # noqa: E402
import config as cfg  # noqa: E402
import cores as paleta  # noqa: E402
import diagnostico  # noqa: E402
import miniatura  # noqa: E402
import perfis  # noqa: E402
import projeto_bambu  # noqa: E402
import registro  # noqa: E402
import slicers  # noqa: E402
from slicers import gcode  # noqa: E402
from agrupar_3mf import imprimibilidade, ler_slots_fusion  # noqa: E402

ARQUIVO_FATIADO = "fatiado.3mf"
PASTA_FATIADOS = "_fatiados"
# A torre cresce com cores e altura: se sair da mesa ou bater na peça, desce e tenta de novo.
# Valores da mesa de 256 mm, proporcionais nas outras.
Y_TORRE = (207.957, 160.0, 110.0)
MESA_DE_REFERENCIA_MM = 256
ERROS_DE_TORRE = {-101, -104}
TOLERANCIA_MM = 0.5
_SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_DESTACADO = getattr(subprocess, "DETACHED_PROCESS", 0)


class ErroLote(projeto_bambu.ErroPeca):
    """Não cabem todas as cópias pedidas numa placa."""

    def __init__(self, pedidas, cabem):
        placas = -(-pedidas // cabem) if cabem else None
        sugestao = f" ({placas} placas)" if placas else ""
        super().__init__(
            f"Cabem {cabem} de {pedidas} cópias numa placa{sugestao}. Use --copias {cabem}, "
            "ou --maximo para fatiar as que cabem."
        )
        self.pedidas, self.cabem, self.placas = pedidas, cabem, placas


class ErroFatiamento(ValueError):
    """O CLI não conseguiu fatiar ou o resultado não bate com a peça."""

    def __init__(self, mensagem, codigo=None):
        super().__init__(mensagem)
        self.codigo = codigo


def _ler_resultado(pasta, codigo_saida):
    try:
        resultado = json.loads((pasta / "result.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        raise ErroFatiamento(
            f"O Bambu Studio não gerou result.json (código de saída {codigo_saida})."
        ) from erro
    if not isinstance(resultado, dict):
        raise ErroFatiamento("O result.json do Bambu Studio veio em formato inesperado.")
    return resultado


def fatiar(exe, projeto, pasta, *, timeout_s=600, executar=subprocess.run):
    """Fatia a placa 1 de `projeto` em `pasta`. Devolve (arquivo fatiado, result.json)."""
    comando = [str(exe), "--arrange", "0", "--slice", "1", "--outputdir", str(pasta),
               "--export-3mf", ARQUIVO_FATIADO, str(projeto)]
    try:
        processo = executar(comando, cwd=pasta, capture_output=True, timeout=timeout_s,
                            check=False, creationflags=_SEM_JANELA)
    except subprocess.TimeoutExpired as erro:
        raise ErroFatiamento(f"O fatiamento passou do tempo limite ({timeout_s:.0f} s).") from erro
    except OSError as erro:
        raise ErroFatiamento(f"Não foi possível executar o Bambu Studio em {exe}: {erro}") from erro

    resultado = _ler_resultado(pasta, processo.returncode)
    codigo = resultado.get("return_code")
    if codigo != 0:
        raise ErroFatiamento(
            f"O Bambu Studio recusou o fatiamento (código {codigo}): "
            f"{resultado.get('error_string', 'sem mensagem')}",
            codigo,
        )
    arquivo = pasta / ARQUIVO_FATIADO
    if not arquivo.is_file():
        raise ErroFatiamento("O Bambu Studio terminou, mas não gravou o 3mf fatiado.")
    return arquivo, resultado


def _dimensoes(resultado):
    """[[largura, profundidade, altura], ...] que o slicer mediu, por objeto, se informou."""
    try:
        objetos = resultado["sliced_plates"][0]["objects"]
        medidas = [[round(o["bbox"][k], 2) for k in ("width", "depth", "height")]
                   for o in objetos]
    except (KeyError, IndexError, TypeError):
        return None
    return medidas or None


def conferir(resumo, medidas, esperado, camada, slots):
    """Divergência aqui é erro: arquivo errado não pode seguir para a pergunta do passo 6."""
    if not resumo.fatiado:
        raise ErroFatiamento("O Bambu Studio terminou, mas o 3mf não ficou fatiado.")
    if resumo.camada_mm is None or abs(resumo.camada_mm - camada) > 1e-6:
        raise ErroFatiamento(f"Camada {resumo.camada_mm} mm no fatiado; o perfil pede {camada} mm.")
    usados = [f for f in resumo.filamentos if f.usado_g > 0]
    if len(usados) != len(slots):
        raise ErroFatiamento(f"{len(usados)} filamentos usados para {len(slots)} slots.")
    for objeto in medidas or ():
        if any(abs(m - e) > TOLERANCIA_MM for m, e in zip(objeto, esperado, strict=True)):
            raise ErroFatiamento(f"Dimensões {objeto} no fatiado; a peça mede {esperado}.")


def _rgb(cor):
    return bambu_3mf.normalizar_hex(cor) if cor else "#CCCCCC"


def _mover_fatiado(arquivo, destino, nome, avisos):
    """Tira o fatiado da pasta temporária antes que ela seja apagada.

    Se o anterior estiver travado (outro programa, antivírus, OneDrive), grava ao lado
    com nome datado em vez de perder minutos de fatiamento.
    """
    final = destino / f"{nome}.gcode.3mf"
    try:
        shutil.move(str(arquivo), str(final))
        return final
    except OSError as erro:
        alternativo = destino / f"{nome} {datetime.now():%Y%m%d-%H%M%S}.gcode.3mf"
        try:
            shutil.move(str(arquivo), str(alternativo))
        except OSError as erro_alt:
            raise ErroFatiamento(
                f"Não foi possível gravar o fatiado em {destino}: {erro}; {erro_alt}"
            ) from erro_alt
        avisos.append(f"{final.name} estava travado ({erro}); gravado como {alternativo.name}")
        return alternativo


def garantir_miniatura(fatiado, slots, avisos):
    """Põe a miniatura no fatiado se o CLI não a regravou, e salva o PNG ao lado.

    Devolve o caminho do PNG (para a nota do registro) ou None se não deu.
    """
    fatiado = Path(fatiado)
    try:
        imagens = miniatura.arquivos(slots)
        with zipfile.ZipFile(fatiado) as z:
            faltam = {k: v for k, v in imagens.items() if k not in z.namelist()}
        if faltam:
            temporario = fatiado.with_name(fatiado.name + ".tmp")
            try:
                with zipfile.ZipFile(fatiado) as velho, \
                        zipfile.ZipFile(temporario, "w", zipfile.ZIP_DEFLATED) as novo:
                    for item in velho.infolist():
                        novo.writestr(item, velho.read(item.filename))
                    for caminho, dados in faltam.items():
                        novo.writestr(caminho, dados)
                os.replace(temporario, fatiado)
            finally:
                temporario.unlink(missing_ok=True)
        png = fatiado.with_name(fatiado.name.removesuffix(".gcode.3mf") + ".png")
        png.write_bytes(imagens["Metadata/plate_1.png"])
        return str(png)
    except (OSError, ValueError, zipfile.BadZipFile) as erro:
        avisos.append(f"Miniatura não gravada: {erro}")
        return None


def ler_materiais(texto):
    """"slot1=PLA,slot2=PETG" → {"slot1": "PLA", "slot2": "PETG"}."""
    materiais = {}
    for item in filter(None, (p.strip() for p in (texto or "").split(","))):
        slot, sinal, material = item.partition("=")
        slot, material = slot.strip().lower(), material.strip()
        if not sinal or not material or not slot.startswith("slot") or not slot[4:].isdigit():
            raise ValueError(f"--materiais: {item!r} não é slotN=MATERIAL")
        materiais[slot] = material
    return materiais


def perfis_dos_slots(slots, materiais, config):
    """Perfil de filamento de cada slot e o material que o usuário pediu."""
    sobrando = set(materiais) - {s["slot"] for s in slots}
    if sobrando:
        raise ValueError(f"--materiais cita slot que a peça não tem: {', '.join(sorted(sobrando))}")
    padrao = config["bambu_studio"]["filamento_padrao"]
    return [cfg.perfil_do_material(materiais[s["slot"]], config) if s["slot"] in materiais
            else padrao for s in slots]


MATERIAIS = ("PETG", "PLA", "ABS", "ASA", "TPU", "PC", "PA")


def _material_do_perfil(nome):
    """PLA, PETG... a partir do nome do perfil de filamento (Bambu PLA Basic @BBL A1)."""
    palavras = nome.upper().replace("-", " ").split()
    return next((m for m in MATERIAIS if m in palavras), None)


def mapa_do_ams(slots, cores_slots, material, arquivo_ams, avisos, catalogo=()):
    """(extrusores, cores do projeto, resumo) com cada slot na bandeja mais parecida."""
    try:
        bandejas, idade = paleta.ler_ams(arquivo_ams)
    except FileNotFoundError as erro:
        raise ValueError(
            f"Sem foto do AMS em {arquivo_ams}: rode status.py --salvar antes do --ams."
        ) from erro
    if not bandejas:
        raise ValueError("A foto do AMS não tem bandejas (impressora sem AMS): fatie sem --ams.")
    if idade > paleta.AMS_VELHO_S:
        avisos.append(f"Foto do AMS de {idade / 60:.0f} min atrás: rode status.py --salvar "
                      "se trocou carretel.")
    pedido = [{"slot": s["slot"], "cor": c, "material": material}
              for s, c in zip(slots, cores_slots, strict=True)]
    resultado = paleta.mapear(pedido, bandejas)
    extrusores = [resultado["mapa"][s["slot"]] for s in slots]
    # Filamento i do projeto com a cor do carretel da bandeja i: o diálogo de impressão
    # do Bambu Studio casa por cor e acerta sozinho. Onde falta carretel, a cor da peça.
    por_bandeja = {b["slot"]: b for b in bandejas}
    trocar = {f["colocar_na_bandeja"]: f["cor"] for f in resultado["faltando"]}
    cores_projeto = []
    for indice in range(1, max(extrusores) + 1):
        bandeja = por_bandeja.get(indice) or {}
        cor = None if bandeja.get("vazia") else bandeja.get("cor")
        if indice in trocar or (cor is None and indice in extrusores):
            cor = trocar.get(indice) or cores_slots[extrusores.index(indice)]
        cores_projeto.append(cor or "#FFFFFF")
    for falta in resultado["faltando"]:
        nome = paleta.nome_no_catalogo(falta["cor"], material, catalogo) if catalogo else None
        falta["nome"] = nome
        avisos.append(
            f"{falta['slot']}: coloque {material or 'filamento'} {nome or falta['cor']} na "
            f"bandeja {falta['colocar_na_bandeja']}")
    return extrusores, cores_projeto, resultado


def _por_unidade(valor, copias):
    return round(valor / copias, 2) if valor is not None else None


def escolher_processo(perfis_bbl, secao, intencao, slots, avisos):
    """Seção bambu_studio com o perfil de processo da intenção (o primeiro que existir)."""
    candidatos = boas_praticas.processos_candidatos(secao["processo"], intencao)
    for nome in candidatos:
        try:
            processo = perfis.resolver(perfis_bbl, "process", nome)
        except perfis.ErroPerfil:
            continue
        if nome != candidatos[0]:
            avisos.append(f"Perfil {candidatos[0]} não existe nesta instalação: usei {nome}.")
        camada = float(processo.get("layer_height", boas_praticas.CAMADA_MODELO))
        if camada != boas_praticas.CAMADA_MODELO:
            fora = boas_praticas.alturas_fora_da_camada(slots, camada)
            if fora:
                avisos.append(
                    f"Camada de {camada} mm: alturas {fora[:5]} mm não são múltiplas dela e "
                    "vão arredondar; para relevo fino, use a intenção padrao.")
        return {**secao, "processo": nome}
    raise perfis.ErroPerfil(f"nenhum perfil de processo encontrado: {candidatos}")


def processar(entrada, config, bambu, *, copias=1, maximo=False, ams=False, materiais=None,
              intencao="padrao", ajustar=True, executar=subprocess.run):
    """Do .3mf da skill ao fatiado conferido. Devolve o relatório.

    `copias` > 1 monta um lote em grade na mesma placa. Se não couberem todas, `ErroLote`;
    com `maximo`, fatia as que cabem e avisa. `ams` usa a foto do AMS (`ams.json`) para
    pôr cada slot no filamento da bandeja certa. `materiais` ({"slot2": "PETG"}) troca o
    perfil de filamento de cada slot citado. `intencao` e a geometria escolhem perfil e
    ajustes de boas práticas; `ajustar=False` usa só o perfil configurado.
    """
    if intencao not in boas_praticas.INTENCOES:
        raise ValueError(f"--intencao: use {', '.join(boas_praticas.INTENCOES)}")
    if copias < 1:
        raise ValueError(f"--copias precisa ser 1 ou mais (veio {copias}).")
    entrada = Path(entrada)
    maquina = config["maquina"]
    mesa = maquina["mesa_mm"]
    slots, avisos = ler_slots_fusion(entrada, agrupado=True, max_slots=maquina["slots"])
    cores = [_rgb(s["cor"]) for s in slots]
    xmin, ymin, zmin, xmax, ymax, zmax = projeto_bambu.caixa(slots)
    largura, profundidade = xmax - xmin, ymax - ymin
    esperado = [round(v, 2) for v in (largura, profundidade, zmax - zmin)]
    if any(v > maquina["limite_mm"] for v in esperado):
        raise projeto_bambu.ErroPeca(
            f"Peça de {esperado} mm não cabe: o limite da {maquina['modelo']} é "
            f"{maquina['limite_mm']} mm."
        )

    secao = config["bambu_studio"]
    versao = bambu.get("versao")
    if versao is None:
        # O projeto precisa de alguma versão nos metadados: só aqui vale a testada.
        avisos.append(f"Versão do Bambu Studio desconhecida: testado na {perfis.VERSAO_TESTADA}.")
        versao = perfis.VERSAO_TESTADA
    elif versao != perfis.VERSAO_TESTADA:
        avisos.append(f"Bambu Studio {versao}: testado na {perfis.VERSAO_TESTADA}.")
    perfis_bbl = perfis.pasta_perfis(bambu["exe"])
    chaves, motivos = {}, []
    if ajustar:
        secao = escolher_processo(perfis_bbl, secao, intencao, slots, avisos)
        chaves, motivos = boas_praticas.ajustes(imprimibilidade(slots), intencao)
    perfis_slots = None
    if materiais:
        perfis_slots = perfis_dos_slots(slots, materiais, config)
        avisos += perfis.combinacoes(perfis_bbl, perfis_slots, secao["mesa"])
    extrusores, cores_projeto, mapa = list(range(1, len(slots) + 1)), cores, None
    if ams:
        arquivo_config = cfg.caminho_config()
        material = _material_do_perfil(perfis_slots[0] if perfis_slots
                                       else secao["filamento_padrao"])
        extrusores, cores_projeto, mapa = mapa_do_ams(
            slots, cores, material,
            paleta.caminho_ams(arquivo_config), avisos, paleta.ler_catalogo(arquivo_config),
        )
    # Perfil de cada filamento do projeto (com --ams, o índice é a bandeja, não o slot).
    perfis_projeto = None
    if perfis_slots:
        perfis_projeto = [secao["filamento_padrao"]] * len(cores_projeto)
        for perfil_slot, extrusor in zip(perfis_slots, extrusores, strict=True):
            perfis_projeto[extrusor - 1] = perfil_slot

    destino = entrada.parent / PASTA_FATIADOS / entrada.stem
    destino.mkdir(parents=True, exist_ok=True)
    ultimo_erro = None
    with tempfile.TemporaryDirectory(dir=destino) as temporario:
        pasta = Path(temporario)
        base = perfis.config_base(perfis_bbl, secao, cores_projeto, versao, perfis_projeto)
        aplicadas, ignoradas = boas_praticas.aplicar(base, chaves)
        if ignoradas:
            avisos.append("Ajustes sem chave no perfil desta instalação, não aplicados: "
                          + ", ".join(ignoradas))
        for y_base in Y_TORRE:
            y_torre = round(y_base * mesa / MESA_DE_REFERENCIA_MM, 3)
            posicoes, cabem = projeto_bambu.grade(
                largura, profundidade, copias, len(slots), y_torre, mesa
            )
            if not posicoes:
                continue
            if len(posicoes) < copias and not maximo:
                raise ErroLote(copias, cabem)
            configuracao = perfis.com_torre(base, y_torre)
            projeto = pasta / "projeto.3mf"
            projeto_bambu.gravar_projeto(
                slots, projeto, configuracao, entrada.stem, versao, posicoes, extrusores
            )
            try:
                arquivo, resultado = fatiar(bambu["exe"], projeto, pasta, executar=executar)
            except ErroFatiamento as erro:
                ultimo_erro = erro
                if erro.codigo in ERROS_DE_TORRE and len(slots) > 1:
                    continue
                raise
            resumo = bambu_3mf.ler_3mf(arquivo)
            medidas = _dimensoes(resultado)
            conferir(resumo, medidas, esperado, float(configuracao["layer_height"]), slots)
            final = _mover_fatiado(arquivo, destino, entrada.stem, avisos)
            png = garantir_miniatura(final, slots, avisos)
            por_filamento = {f.slot: f for f in resumo.filamentos}
            usados = [por_filamento.get(e) for e in extrusores]
            if None in usados:  # slice_info sem id: cai na ordem, como antes do --ams
                usados = list(resumo.filamentos)
            n = len(posicoes)
            if n < copias:
                avisos.append(f"Cabem {n} de {copias} cópias: fatiei {n}.")
            filamentos = [
                {"slot": s["slot"], "cor": f.cor_hex, "g": f.usado_g}
                for s, f in zip(slots, usados, strict=True)
            ]
            relatorio = {
                "arquivo": str(final),
                "tempo_s": resumo.tempo_estimado_s,
                "peso_g": resumo.peso_g,
                "camadas": resumo.camadas_total,
                "camada_mm": resumo.camada_mm,
                "dimensoes_mm": medidas[0] if medidas else esperado,
                "filamentos": filamentos,
                "avisos": avisos + list(resumo.avisos),
                "miniatura": png,
            }
            if ajustar and (aplicadas or intencao != "padrao"):
                relatorio["ajustes"] = {"intencao": intencao, "processo": secao["processo"],
                                        "chaves": aplicadas, "motivos": motivos}
            if n > 1:
                relatorio["copias"] = n
                relatorio["por_unidade"] = {
                    "tempo_s": _por_unidade(resumo.tempo_estimado_s, n),
                    "peso_g": _por_unidade(resumo.peso_g, n),
                    "filamentos": [dict(f, g=_por_unidade(f["g"], n)) for f in filamentos],
                }
            if perfis_slots:
                relatorio["perfis_filamento"] = {
                    s["slot"]: nome for s, nome in zip(slots, perfis_slots, strict=True)
                }
            if mapa is not None:
                relatorio["ams"] = {
                    "bandeja": dict(zip((s["slot"] for s in slots), extrusores, strict=True)),
                    "delta_e": mapa["delta_e"],
                    "faltando": mapa["faltando"],
                }
            return relatorio
    if ultimo_erro:
        raise ErroFatiamento(
            f"Sem lugar para a torre de purga nesta mesa. {ultimo_erro}", ultimo_erro.codigo
        )
    raise projeto_bambu.ErroPeca(
        f"Peça multicor de {largura:.0f} × {profundidade:.0f} mm não deixa lugar para a torre de "
        f"purga: reduza um dos lados para até {projeto_bambu.maior_lado_multicor(mesa):.0f} mm."
    )


def abrir_no_bambu(exe, arquivo):
    """Só mostra o arquivo. Imprimir continua sendo clique do usuário."""
    subprocess.Popen([str(exe), str(arquivo)], creationflags=_DESTACADO, close_fds=True)


def _main_gcode(args, config, nome_slicer):
    """PrusaSlicer e Cura: G-code conferido, anotado no registro. Não abre nada."""
    achado = slicers.achar(nome_slicer, config)
    if not achado["exe"]:
        cfg.imprimir_json({"erro": achado.get("erro") or f"{nome_slicer} não encontrado: "
                           "grave o caminho em slicer.exe"})
        return 4
    try:
        relatorio = gcode.processar(args.entrada, config, nome_slicer, achado["exe"])
    except gcode.ErroGcode as erro:
        cfg.imprimir_json({"erro": str(erro)})
        return 3
    except (OSError, ValueError, KeyError) as erro:
        cfg.imprimir_json({"erro": str(erro)})
        return 2
    try:
        relatorio["registro"] = registro.anotar(
            relatorio, Path(args.entrada).stem, args.entrada, config,
            modelador=args.modelador, documento=args.documento, id_peca=args.id_peca,
        )
    except OSError as erro:
        relatorio["avisos"].append(f"Registro local não gravado: {erro}")
    if args.abrir:
        relatorio["avisos"].append(f"--abrir só vale para Bambu Studio e Orca: abra o G-code "
                                   f"no {nome_slicer} se quiser conferir.")
    cfg.imprimir_json(relatorio)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("entrada", help=".3mf gerado no passo 3")
    parser.add_argument("--copias", type=int, default=1,
                        help="quantas cópias na mesma placa (lote), padrão 1")
    parser.add_argument("--maximo", action="store_true",
                        help="com --copias: se não couberem todas, fatia as que cabem")
    parser.add_argument("--intencao", choices=boas_praticas.INTENCOES, default="padrao",
                        help="padrao (0,12 mm), detalhe, rapido (0,24 mm) ou resistente")
    parser.add_argument("--sem-ajustes", action="store_true",
                        help="não aplica as boas práticas: só o perfil configurado")
    parser.add_argument("--materiais", metavar="slot1=PLA,slot2=PETG",
                        help="filamento de cada slot; padrão: bambu_studio.filamento_padrao")
    parser.add_argument("--ams", action="store_true",
                        help="põe cada slot na bandeja de cor mais parecida (ams.json)")
    parser.add_argument("--abrir", action="store_true", help="mostra o fatiado no Bambu Studio")
    parser.add_argument("--modelador", help="3dbuilds, fusion ou blender, para o registro")
    parser.add_argument("--documento", help="nome do documento no modelador, para o registro")
    parser.add_argument("--id", dest="id_peca",
                        help="força o id no registro (ex. A07)")
    args = parser.parse_args(argv)

    try:
        config = cfg.carregar()
        if args.id_peca is not None:
            registro.validar_id(args.id_peca, config["registro"]["prefixo_id"])
    except ValueError as erro:
        cfg.imprimir_json({"erro": str(erro)})
        return 2
    try:
        nome_slicer = slicers.nome(config)
    except ValueError as erro:
        cfg.imprimir_json({"erro": str(erro)})
        return 2
    if nome_slicer not in slicers.NATIVOS:
        return _main_gcode(args, config, nome_slicer)
    if nome_slicer == "orca":
        bambu = {**slicers.achar("orca", config), "versao": None}
    else:
        bambu = diagnostico.achar_bambu_studio(config)
    if not bambu["exe"]:
        quem = "OrcaSlicer" if nome_slicer == "orca" else "Bambu Studio"
        cfg.imprimir_json({"erro": bambu.get("erro") or f"{quem} não encontrado."})
        return 4
    try:
        relatorio = processar(args.entrada, config, bambu,
                              copias=args.copias, maximo=args.maximo, ams=args.ams,
                              materiais=ler_materiais(args.materiais),
                              intencao=args.intencao, ajustar=not args.sem_ajustes)
    except ErroLote as erro:
        cfg.imprimir_json({"erro": str(erro), "pedidas": erro.pedidas, "cabem": erro.cabem,
                           "placas": erro.placas})
        return 2
    except ErroFatiamento as erro:
        cfg.imprimir_json({"erro": str(erro), "codigo": erro.codigo})
        return 3
    except (OSError, ValueError, KeyError) as erro:
        cfg.imprimir_json({"erro": str(erro)})
        return 2
    # Depois do fatiamento conferido: falha aqui não pode custar o arquivo pronto.
    try:
        relatorio["registro"] = registro.anotar(
            relatorio, Path(args.entrada).stem, args.entrada, config,
            modelador=args.modelador, documento=args.documento, id_peca=args.id_peca,
        )
    except OSError as erro:
        relatorio["avisos"].append(f"Registro local não gravado: {erro}")
    if args.abrir:
        try:
            abrir_no_bambu(bambu["exe"], relatorio["arquivo"])
        except OSError as erro:
            relatorio["avisos"].append(f"Não abri no Bambu Studio: {erro}")
    cfg.imprimir_json(relatorio)
    return 0


if __name__ == "__main__":
    sys.exit(main())
