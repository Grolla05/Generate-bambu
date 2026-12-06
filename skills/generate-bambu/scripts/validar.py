"""Passo 1c: confere a imprimibilidade do .3mf bruto antes de mostrar a peça.

    python validar.py <bruto>.3mf [--slots N] [--camada 0.12]

Lê o 3MF que o modelador exportou (ou um já agrupado), não grava nada e devolve JSON:
{"imprimibilidade": [...], "erros": n, "avisos": n, "bandas_cor": {...}}. Cada item
traz codigo, nivel, slot, corpo e msg. Item com nivel "erro" quase sempre estraga a
impressão: conserte antes de mostrar. "aviso" vai para o resumo do passo 1e.
"bandas_cor" conta, pela malha, as camadas com mais de uma cor e as trocas de
filamento (bandas_de_cor do agrupar_3mf): no Fusion confere o número do 1c; em malha
com pedaços soltos ou 3MF já agrupado, é a conta exata.

Códigos de saída: 0 conferido (com ou sem problemas), 2 entrada inválida. Stdlib pura.
"""

import argparse
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "helpers"))

import config as cfg  # noqa: E402
from agrupar_3mf import CAMADA_MM, bandas_de_cor, imprimibilidade, ler_slots_fusion  # noqa: E402


def validar(entrada, max_slots, camada=CAMADA_MM):
    """Relatório de imprimibilidade de um 3MF bruto ou já agrupado."""
    try:
        slots, _ = ler_slots_fusion(entrada, max_slots=max_slots)
    except ValueError:
        slots, _ = ler_slots_fusion(entrada, agrupado=True, max_slots=max_slots)
    problemas = imprimibilidade(slots, camada)
    return {
        "arquivo": str(entrada),
        "imprimibilidade": problemas,
        "erros": sum(p["nivel"] == "erro" for p in problemas),
        "avisos": sum(p["nivel"] == "aviso" for p in problemas),
        "bandas_cor": bandas_de_cor(slots, camada),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("entrada", help=".3mf exportado pelo modelador")
    parser.add_argument("--slots", type=int, help="slots da impressora; padrão: configuração")
    parser.add_argument("--camada", type=float, default=CAMADA_MM, help="altura de camada em mm")
    args = parser.parse_args(argv)
    try:
        slots = args.slots or cfg.carregar()["maquina"]["slots"]
        relatorio = validar(args.entrada, slots, args.camada)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError) as erro:
        cfg.imprimir_json({"erro": str(erro)})
        return 2
    cfg.imprimir_json(relatorio)
    return 0


if __name__ == "__main__":
    sys.exit(main())
