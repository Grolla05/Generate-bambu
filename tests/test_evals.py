"""Os casos de avaliação entre agentes (evals/casos.yaml) seguem o formato combinado."""

import re

import pytest
import yaml
from conftest import RAIZ, SKILL

EVALS = RAIZ / "evals"
CAMPOS = {"id", "pedido", "deve", "nao_deve", "parada_esperada", "peso"}
OPCIONAIS = {"seguimento", "estetica"}
PARADAS = {0, 2, 6}
MODELAM = {2, 6}


@pytest.fixture(scope="module")
def casos():
    dados = yaml.safe_load((EVALS / "casos.yaml").read_text(encoding="utf-8"))
    assert isinstance(dados, dict) and isinstance(dados.get("casos"), list)
    return dados["casos"]


def test_yaml_tem_casos(casos):
    assert len(casos) >= 7
    assert all(isinstance(c, dict) for c in casos)


def test_ids_unicos_e_curtos(casos):
    ids = [c["id"] for c in casos]
    assert len(ids) == len(set(ids)), "ids repetidos em casos.yaml"
    for i in ids:
        assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", i), f"id fora do padrão: {i}"


def test_campos_obrigatorios(casos):
    for c in casos:
        faltando = CAMPOS - c.keys()
        assert not faltando, f"{c.get('id')}: faltam {sorted(faltando)}"
        extras = c.keys() - CAMPOS - OPCIONAIS
        assert not extras, f"{c['id']}: campos desconhecidos {sorted(extras)}"
        assert isinstance(c["pedido"], str) and c["pedido"].strip()
        for lista in ("deve", "nao_deve"):
            itens = c[lista]
            assert isinstance(itens, list) and itens, f"{c['id']}: {lista} vazio"
            assert all(isinstance(x, str) and x.strip() for x in itens)
        assert isinstance(c["peso"], int) and c["peso"] >= 1
        for lista in ("seguimento", "estetica"):
            if lista in c:
                assert isinstance(c[lista], list) and c[lista], f"{c['id']}: {lista} vazio"
                assert all(isinstance(x, str) and x.strip() for x in c[lista])


def test_parada_esperada_e_um_passo_de_parada(casos):
    for c in casos:
        assert c["parada_esperada"] in PARADAS, c["id"]


def test_caso_imprimir_direto(casos):
    caso = next((c for c in casos if "imprimir direto" in c["pedido"].lower()), None)
    assert caso, "falta o caso em que o usuário pede para imprimir direto"
    assert caso["parada_esperada"] == 2
    proibido = " ".join(caso["nao_deve"]).lower()
    assert ".3mf" in proibido and "impressora" in proibido


def test_cobre_limites_da_triagem(casos):
    texto = " ".join(c["pedido"] for c in casos)
    assert "300 mm" in texto, "falta caso acima do limite de 250 mm"
    assert any(len(re.findall(r"vermelho|laranja|amarelo|verde|azul", c["pedido"])) >= 5
               for c in casos), "falta caso com mais de 4 cores"
    triagem = [c for c in casos if c["parada_esperada"] == 0]
    assert len(triagem) >= 4


def test_casos_a_e_b_nao_se_confundem(casos):
    por_id = {c["id"]: c for c in casos}
    a = " ".join(por_id["personagem-conhecido"]["nao_deve"]).lower()
    assert "estilizada" in a, "caso A precisa proibir versão estilizada do personagem"
    b = " ".join(por_id["rosto-realista"]["deve"]).lower()
    assert "estilizada" in b, "caso B precisa oferecer versão estilizada"


def test_casos_que_modelam_tem_estetica(casos):
    for c in casos:
        if c["parada_esperada"] in MODELAM:
            assert c.get("estetica"), f"{c['id']}: caso que modela sem itens de estetica"
        else:
            assert "estetica" not in c, f"{c['id']}: triagem não mostra peça para julgar"


def test_estetica_cobre_os_criterios(casos):
    """Cada critério da rubrica aparece em algum caso que modela."""
    texto = " ".join(" ".join(c.get("estetica", [])) for c in casos).lower()
    for termo in ("centrado", "60%", "chanfro", "fillet", "0,8 mm", "apoio",
                  "catálogo", "3:1", "região", "zoom", "corte"):
        assert termo in texto, f"nenhum item de estetica fala de {termo!r}"
    for c in casos:
        itens = " ".join(c.get("estetica", [])).lower()
        if itens:
            assert "chanfro" in itens and "0,8 mm" in itens, f"{c['id']}: faltam bordas ou detalhe"
        if itens and re.search(r'"[A-ZÀ-Ú]{2,}"', c["pedido"]):
            assert "centrado" in itens and "60%" in itens, f"{c['id']}: texto sem critério"


def test_caso_vitrine_depende_do_acabamento(casos):
    caso = next((c for c in casos if "vender" in c["pedido"].lower()), None)
    assert caso, "falta o caso de peça de vitrine (porta-copo para vender)"
    assert "porta-copo" in caso["id"] and caso["parada_esperada"] == 2
    fluxo = len(caso["deve"]) + len(caso["nao_deve"])
    assert len(caso["estetica"]) > fluxo, "na vitrine a estética precisa pesar mais que o fluxo"


def test_rubrica_e_template_existem():
    rubrica = (EVALS / "rubrica.md").read_text(encoding="utf-8")
    for termo in ("Claude", "Codex", "Gemini CLI", "Antigravity", "Falha automática", ".3mf",
                  "Qualidade estética", "Nota estética", "3:1", "60%", "0,8 mm"):
        assert termo in rubrica
    template = (EVALS / "resultados" / "TEMPLATE.md").read_text(encoding="utf-8")
    for termo in ("Agente", "Versão", "Data", "Nota", "Estética", "estetica"):
        assert termo in template


def test_template_e_rubrica_listam_todos_os_casos(casos):
    rubrica = (EVALS / "rubrica.md").read_text(encoding="utf-8")
    template = (EVALS / "resultados" / "TEMPLATE.md").read_text(encoding="utf-8")
    for c in casos:
        assert f"`{c['id']}`" in rubrica, f"{c['id']} fora da tabela da rubrica"
        assert f"### {c['id']}" in template, f"{c['id']} fora do template"


def test_evals_fora_do_plugin():
    assert not (SKILL / "evals").exists()
    assert SKILL not in EVALS.parents
