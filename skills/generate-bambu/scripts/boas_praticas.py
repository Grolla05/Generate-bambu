"""Boas práticas no slicer: escolhe o perfil de processo e ajusta chaves pela peça.

Duas entradas:
- a **intenção** do usuário: `padrao` (0,12 mm, como sempre), `detalhe` (0,12 mm com
  parede externa e aceleração mais lentas), `rapido` (0,24 mm, que ainda é múltiplo da
  camada de 0,12 em que a peça foi modelada) ou `resistente` (0,12 mm com mais paredes e
  preenchimento);
- a **geometria**, lida dos avisos de imprimibilidade do agrupar_3mf: base pequena pede
  brim, peça esbelta pede aceleração menor, balanço acima de 60° pede suporte.

Tudo é regra pura: `ajustes()` devolve o perfil, as chaves e o motivo de cada uma, e o
`perfis.config_base` aplica só chaves que existem no perfil resolvido (mais as de
`CHAVES_EXTRAS`). Valores conferidos nos perfis BBL do Bambu Studio
(`fdm_process_common`, `fdm_process_single_0.12`, `0.20mm Strength @BBL A1`); ver
`referencias/boas-praticas.md`. Stdlib pura.
"""

INTENCOES = ("padrao", "detalhe", "rapido", "resistente")
CAMADA_MODELO = 0.12
# Chave que o Bambu Studio aceita no projeto mesmo sem estar nos perfis BBL.
CHAVES_EXTRAS = {"brim_type"}

# Perfil de processo por intenção, pelo prefixo antes de "@BBL <máquina>".
_PROCESSO = {"rapido": ("0.24mm Draft", "0.24mm Standard")}
_DETALHE = {"outer_wall_speed": 60, "default_acceleration": 4000,
            "outer_wall_acceleration": 2000}
_RESISTENTE = {"wall_loops": 4, "sparse_infill_density": "25%"}
_ESBELTA = {"default_acceleration": 2000, "outer_wall_acceleration": 1500,
            "outer_wall_speed": 100}
_BRIM = {"brim_type": "outer_only", "brim_width": 5}
_SUPORTE = {"enable_support": 1, "support_type": "tree(auto)"}


def _maquina_do_processo(processo):
    """'0.12mm Fine @BBL A1' → '@BBL A1'."""
    _, sep, resto = processo.partition("@BBL")
    return sep + resto if sep else None


def processos_candidatos(processo_configurado, intencao):
    """Perfis a tentar, em ordem, para a intenção. O configurado é sempre o último."""
    maquina = _maquina_do_processo(processo_configurado)
    nomes = [f"{p} {maquina}" for p in _PROCESSO.get(intencao, ())] if maquina else []
    return nomes + [processo_configurado]


def _no_formato(valor, atual):
    """Mesmo formato do perfil: lista de string (vetor por extrusor) ou string."""
    texto = str(valor)
    return [texto] * max(1, len(atual)) if isinstance(atual, list) else texto


def ajustes(problemas, intencao="padrao"):
    """(chaves, motivos) para a intenção e os avisos de imprimibilidade da peça.

    `problemas` vem de agrupar_3mf.imprimibilidade(): só os códigos importam aqui.
    """
    if intencao not in INTENCOES:
        raise ValueError(f"intenção desconhecida: {intencao!r}; use {', '.join(INTENCOES)}")
    chaves, motivos = {}, []

    def usar(tabela, motivo):
        novas = {k: v for k, v in tabela.items() if k not in chaves}
        if novas:
            chaves.update(novas)
            motivos.append({"motivo": motivo, "chaves": sorted(novas)})

    codigos = {p["codigo"]: p for p in problemas}
    if "pode_tombar" in codigos:
        usar(_ESBELTA, "peça alta sobre base estreita: aceleração e parede externa mais "
                       "lentas para não balançar")
    if intencao == "detalhe":
        usar(_DETALHE, "detalhe: parede externa e aceleração mais lentas, acabamento melhor")
    if intencao == "resistente":
        usar(_RESISTENTE, "resistente: 4 paredes e 25% de preenchimento")
    if "base_pequena" in codigos or "pode_tombar" in codigos:
        usar(_BRIM, "base pequena: brim de 5 mm segura a primeira camada")
    balanco = codigos.get("balanco")
    if balanco and "suporte" in balanco["msg"]:
        usar(_SUPORTE, "balanço acima de 60°: suporte em árvore só onde precisa")
    return chaves, motivos


def aplicar(config, chaves):
    """Aplica as chaves na config do projeto, no formato de cada uma.

    Devolve (aplicadas, ignoradas): chave que o perfil resolvido não tem (outra versão do
    Bambu Studio) fica de fora em vez de inventar configuração.
    """
    aplicadas, ignoradas = {}, []
    for chave, valor in chaves.items():
        if chave not in config and chave not in CHAVES_EXTRAS:
            ignoradas.append(chave)
            continue
        config[chave] = _no_formato(valor, config.get(chave))
        aplicadas[chave] = config[chave]
    if aplicadas:
        # O Bambu Studio marca o que o projeto mudou em relação ao perfil do sistema.
        diferentes = list(config.get("different_settings_to_system") or [""])
        atuais = set(filter(None, diferentes[0].split(";")))
        diferentes[0] = ";".join(sorted(atuais | set(aplicadas)))
        config["different_settings_to_system"] = diferentes
    return aplicadas, ignoradas


def alturas_fora_da_camada(slots, camada):
    """Alturas (mm) de vértice que não caem em múltiplo de `camada`."""
    fora = set()
    zmin = min(v[2] for s in slots for v in s["verts"])
    for s in slots:
        for v in s["verts"]:
            altura = round(v[2] - zmin, 3)
            if abs(altura / camada - round(altura / camada)) > 0.02:
                fora.add(altura)
    return sorted(fora)
