"""Monta o `project_settings.config` a partir dos perfis do Bambu Studio instalado.

Os arquivos de resources/profiles/BBL são parciais (`inherits` e `include`), e sem
esta configuração completa o CLI cai com access violation num 3MF sem projeto. Lê do
programa instalado, em vez de copiar perfis para cá, porque eles são AGPL.

Conferido com o Bambu Studio 02.08.03.66 (a interface recusa o projeto com "Invalid
configuration file" se algum vetor não tiver um valor por filamento). A matriz de
purga fica de fora de propósito: o CLI calcula pelas cores.

Stdlib pura.
"""

import functools
import json
from pathlib import Path

VERSAO_TESTADA = "02.08.03.66"
# Chave do perfil de filamento que não é vetor por filamento.
_NAO_VETOR = {
    "type", "name", "inherits", "from", "setting_id", "instantiation", "description",
    "compatible_printers", "compatible_printers_condition", "filament_id",
    "is_custom_defined", "include",
}
# Campos do perfil que não existem na configuração do projeto.
_FORA_DO_PROJETO = {
    "type", "name", "inherits", "include", "setting_id", "instantiation", "description",
    "is_custom_defined", "compatible_printers", "compatible_printers_condition",
    "adaptive_layer_height", "extruder_clearance_radius", "extruder_height_gap",
    "filament_contact_safe", "filament_emission_safe", "filament_ingredients_safe",
    "filament_long_retractions_when_ec", "filament_retraction_distances_when_ec",
    "layer_time_smoothing", "layer_time_smoothing_threshold", "only_one_wall_top",
    "wall_infill_order",
}
# Vetores por filamento que nenhum perfil traz; sem eles o CLI grava um valor só.
_VETORES_DO_PROJETO = {
    "default_filament_colour": "",
    "enable_overhang_bridge_fan": "1",
    "enable_pressure_advance": "0",
    "filament_change_length_nc": "10",
    "filament_is_mixed": "0",
    "filament_map": "1",
    "filament_mixed_components": "",
    "filament_mixed_gradient": "0",
    "filament_mixed_gradient_curve": "",
    "filament_mixed_gradient_per_part": "0",
    "filament_mixed_gradient_range": "",
    "filament_mixed_sublayer_ratios": "",
    "filament_nozzle_map": "0",
    "filament_volume_map": "0",
    "first_x_layer_fan_speed": "0",
    "first_x_layer_part_fan_speed": "0",
    "ironing_fan_speed": "-1",
    "overhang_threshold_participating_cooling": "95%",
    "pressure_advance": "0.02",
}


class ErroPerfil(ValueError):
    """Perfil pedido não existe na instalação do Bambu Studio."""


def pasta_perfis(exe):
    return Path(exe).parent / "resources" / "profiles" / "BBL"


@functools.lru_cache(maxsize=None)
def _indice(pasta, tipo):
    """{nome do perfil: arquivo}. Varre e decodifica centenas de JSON: por isso fica em cache
    por (pasta, tipo) durante o processo. O dict é compartilhado: só leia, nunca altere."""
    indice = {}
    for arquivo in (Path(pasta) / tipo).rglob("*.json"):
        try:
            indice[json.loads(arquivo.read_text(encoding="utf-8-sig"))["name"]] = arquivo
        except (KeyError, TypeError, ValueError):
            continue
    return indice


def resolver(pasta, tipo, nome, indice=None):
    """Perfil completo: herança primeiro, depois `include`, e o próprio arquivo por cima."""
    indice = _indice(pasta, tipo) if indice is None else indice
    if nome not in indice:
        raise ErroPerfil(f"perfil de {tipo} não encontrado: {nome}")
    dados = json.loads(indice[nome].read_text(encoding="utf-8-sig"))
    completo = {}
    if dados.get("inherits"):
        completo = resolver(pasta, tipo, dados["inherits"], indice)
    for incluido in dados.get("include") or []:
        completo.update(resolver(pasta, tipo, incluido, indice))
    completo.update(dados)
    return completo


def _vetores_de_filamento(filamentos):
    vetores = {}
    for chave in sorted(set().union(*filamentos) - _NAO_VETOR):
        valores = []
        for filamento in filamentos:
            valor = filamento.get(chave)
            if valor is not None:
                valores += valor if isinstance(valor, list) else [valor]
        vetores[chave] = valores
    return vetores


def config_projeto(pasta, bambu, cores, versao, y_torre, filamentos=None):
    """Config do projeto para N filamentos. `bambu` é a seção bambu_studio da configuração."""
    return com_torre(config_base(pasta, bambu, cores, versao, filamentos), y_torre)


def com_torre(base, y_torre):
    """Cópia da config base com a torre de purga em `y_torre`: muda a cada tentativa."""
    return {**base, "wipe_tower_y": [str(y_torre)] * 2}


def config_base(pasta, bambu, cores, versao, filamentos=None):
    """Tudo o que não depende da posição da torre: monte uma vez antes das tentativas.

    `filamentos`: nome do perfil de filamento de cada slot; padrão, o `filamento_padrao`
    em todos.
    """
    impressora, processo = bambu["impressora"], bambu["processo"]
    n = len(cores)
    nomes = list(filamentos or [bambu["filamento_padrao"]] * n)
    if len(nomes) != n:
        raise ValueError(f"{len(nomes)} perfis de filamento para {n} cores")
    resolvidos = {nome: resolver(pasta, "filament", nome) for nome in dict.fromkeys(nomes)}
    por_slot = [resolvidos[nome] for nome in nomes]
    config = {
        **resolver(pasta, "machine", impressora),
        **resolver(pasta, "process", processo),
        **_vetores_de_filamento(por_slot),
    }
    for chave in _FORA_DO_PROJETO:
        config.pop(chave, None)
    config.update({k: [v] * n for k, v in _VETORES_DO_PROJETO.items()})
    camada = float(config["layer_height"])
    config.update({
        # Sem isto a primeira camada do perfil fura a regra de alturas em múltiplos da camada.
        "initial_layer_print_height": f"{2 * camada:.2f}",
        "from": "project",
        "name": "project_settings",
        "version": versao,
        "printer_settings_id": impressora,
        "print_settings_id": processo,
        "print_compatible_printers": [impressora],
        "curr_bed_type": bambu["mesa"],
        "filament_settings_id": nomes,
        "filament_ids": [f.get("filament_id", "") for f in por_slot],
        "filament_colour": list(cores),
        "filament_self_index": [str(i + 1) for i in range(n)],
        "flush_volumes_vector": ["140", "140"] * n,
        "extruder_ams_count": ["1#0|4#0", "1#0|4#0"],
        "extruder_nozzle_stats": ["Standard#1"],
        "inherits_group": [""] * (n + 2),
        "different_settings_to_system": [""] * (n + 2),
        "wipe_tower_x": ["15", "15"],
    })
    return config


_TEMPERATURA_DA_MESA = {
    "Textured PEI Plate": "textured_plate_temp",
    "Cool Plate": "cool_plate_temp",
    "Engineering Plate": "eng_plate_temp",
    "High Temp Plate": "hot_plate_temp",
}


def _primeiro(valor):
    return valor[0] if isinstance(valor, list) and valor else valor


def combinacoes(pasta, nomes, mesa="Textured PEI Plate"):
    """Avisos de mistura ruim de filamentos na mesma peça. Não bloqueia."""
    perfis_ = [resolver(pasta, "filament", nome) for nome in dict.fromkeys(nomes)]
    tipos = {str(_primeiro(p.get("filament_type")) or "").upper() for p in perfis_}
    avisos = []
    if "PLA" in tipos and "PETG" in tipos:
        avisos.append("PLA e PETG na mesma peça quase não grudam um no outro: deixe as cores "
                      "lado a lado em vez de empilhadas, ou use um material só.")
    if "TPU" in tipos:
        avisos.append("TPU pelo AMS/AMS Lite não é recomendado (enrosca no caminho): use o "
                      "carretel externo, com TPU como cor única.")
    chave = _TEMPERATURA_DA_MESA.get(mesa, "hot_plate_temp")
    temperaturas = {}
    for p in perfis_:
        try:
            temperaturas[p.get("name")] = float(_primeiro(p.get(chave)))
        except (TypeError, ValueError):
            continue
    if temperaturas and max(temperaturas.values()) - min(temperaturas.values()) > 15:
        faixa = ", ".join(f"{n} {t:.0f} °C" for n, t in temperaturas.items())
        avisos.append(f"Temperaturas de mesa muito diferentes ({faixa}): a primeira camada "
                      "de algum material vai sofrer.")
    return avisos
