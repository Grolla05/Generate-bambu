"""O contrato de corpos vale igual no helper, na receita do Fusion e na do Blender."""

import contextlib
import io
import json
import re
import sys
import types
from types import SimpleNamespace as Obj

import agrupar_3mf as ag
import pytest
from conftest import SKILL

FUSION_API = (SKILL / "referencias" / "fusion-api.md").read_text(encoding="utf-8")
HELPER_BLENDER = (SKILL / "helpers" / "blender_3mf.py").read_text(encoding="utf-8")


def _literal(nome):
    m = re.search(rf"^{nome} = r'(.+)'$", FUSION_API, re.MULTILINE)
    assert m, f"{nome} sumiu de fusion-api.md"
    return m.group(1)


@pytest.mark.parametrize("nome", ["slot1_base", "slot4_texto_12", "slot2_a_b"])
def test_nome_dentro_do_contrato(nome):
    assert ag.RE_SLOT.match(nome)


@pytest.mark.parametrize(
    "nome", ["slot10abc", "slot1", "base_slot1", "SLOT1_x", "Slot1_x", "slot01_x", "slot1_"]
)
def test_nome_fora_do_contrato(nome):
    assert not ag.RE_SLOT.match(nome)


@pytest.mark.parametrize("nome", ["slot0_x", "slot5_base"])
def test_numero_fora_do_intervalo_e_lido_para_dar_erro_claro(nome):
    assert not 1 <= int(ag.RE_SLOT.match(nome).group(1)) <= ag.MAX_SLOTS


@pytest.mark.parametrize("nome", ["cor_#e8b647", "bubble_#e8b647"])
def test_prefixo_de_cor_novo_e_antigo(nome):
    assert ag.RE_COR.match(nome).group(1) == "#e8b647"


@pytest.mark.parametrize("nome", ["#e8b647", "cor_#E8B647", "cor_#e8b64", "Steel - Satin"])
def test_cor_fora_do_contrato(nome):
    assert not ag.RE_COR.match(nome)


def test_receita_do_fusion_usa_a_mesma_regex_do_helper():
    assert _literal("RE_SLOT") == ag.RE_SLOT.pattern
    assert _literal("RE_COR") == ag.RE_COR.pattern


def test_blender_importa_o_contrato_em_vez_de_repetir():
    assert "from agrupar_3mf import" in HELPER_BLENDER
    assert "re.compile" not in HELPER_BLENDER


def _ponto(x, y, z):
    return Obj(x=x, y=y, z=z)


def _face(nz):
    """Face com a normal de componente z `nz` (0 = parede vertical, ~0,7 = chanfro)."""
    return Obj(pointOnFace=None, evaluator=Obj(getNormalAtPoint=lambda _: (True, Obj(z=nz))))


def _aresta_na_mesa(nz_lado):
    """Aresta em z = 0 entre o fundo (normal -z) e a face do lado."""
    caixa = Obj(minPoint=_ponto(0, 0, 0), maxPoint=_ponto(1, 0, 0))
    return Obj(boundingBox=caixa, faces=[_face(-1.0), _face(nz_lado)])


def _faces_da_caixa(x0, y0, z0, x1, y1, z1):
    """Fundo (normal -z) e topo (+z) de um corpo em forma de caixa, com área em cm²."""
    def plana(z, nz):
        caixa = Obj(minPoint=_ponto(x0, y0, z), maxPoint=_ponto(x1, y1, z))
        return Obj(boundingBox=caixa, area=(x1 - x0) * (y1 - y0), pointOnFace=None,
                   evaluator=Obj(getNormalAtPoint=lambda _: (True, Obj(z=nz))))
    return [plana(z0, -1.0), plana(z1, 1.0)]


def _corpo(nome, z0=0.0, z1=0.12, cor="cor_#112233", solido=True, x0=0.0, arestas=(),
           y0=0.0, lado=1.0):
    """Unidades da API: cm. Caixa de `lado` × `lado` cm (1 × 1 por padrão)."""
    return Obj(
        name=nome,
        edges=list(arestas),
        faces=_faces_da_caixa(x0, y0, z0, x0 + lado, y0 + lado, z1),
        isSolid=solido,
        volume=1.0,
        appearance=Obj(name=cor) if cor else None,
        boundingBox=Obj(minPoint=_ponto(x0, y0, z0), maxPoint=_ponto(x0 + lado, y0 + lado, z1)),
    )


class _Corpos(list):
    @property
    def count(self):
        return len(self)


class _Bloco:
    """Corpo temporário do TemporaryBRepManager falso: os corpos são caixas."""

    def __init__(self, caixa):
        self.caixa = caixa     # [x0, y0, z0, x1, y1, z1] ou None (vazio)

    @property
    def volume(self):
        if not self.caixa:
            return 0.0
        x0, y0, z0, x1, y1, z1 = self.caixa
        return (x1 - x0) * (y1 - y0) * (z1 - z0)


def _caixa_de(corpo):
    if isinstance(corpo, _Bloco):
        return corpo.caixa and list(corpo.caixa)
    mn, mx = corpo.boundingBox.minPoint, corpo.boundingBox.maxPoint
    return [mn.x, mn.y, mn.z, mx.x, mx.y, mx.z]


def _intersecao(alvo, ferramenta, _tipo):
    a, b = alvo.caixa, _caixa_de(ferramenta)
    if not a or not b:
        alvo.caixa = None
        return True
    c = [max(a[i], b[i]) for i in range(3)] + [min(a[i], b[i]) for i in range(3, 6)]
    alvo.caixa = c if all(c[i] < c[i + 3] for i in range(3)) else None
    return True


def _mover(bloco, matriz):
    t = matriz.translation
    if bloco.caixa:
        d = (t.x, t.y, t.z) * 2
        bloco.caixa = [v + dv for v, dv in zip(bloco.caixa, d, strict=True)]
    return True


def _caixa_orientada(centro, _comprimento, _largura, lx, ly, lz):
    return Obj(caixa=[centro.x - lx / 2, centro.y - ly / 2, centro.z - lz / 2,
                      centro.x + lx / 2, centro.y + ly / 2, centro.z + lz / 2])


def _matriz():
    return Obj(translation=Obj(x=0, y=0, z=0))


def _validar(corpos, camada=0.012, extras=(), curva=False, interferencias=()):
    """Roda o bloco de validação de fusion-api.md com um `adsk` falso."""
    raiz = Obj(id="raiz", name="raiz", bRepBodies=_Corpos(corpos))
    outros = [Obj(id=f"c{i}", name=f"c{i}", bRepBodies=_Corpos([b])) for i, b in enumerate(extras)]
    parametro = Obj(value=camada) if camada else None
    design = Obj(
        rootComponent=raiz,
        allComponents=[raiz, *outros],
        userParameters=Obj(itemByName=lambda _: parametro),
        createInterferenceInput=lambda colecao: colecao,
        analyzeInterference=lambda _: list(interferencias),
    )
    adsk = types.ModuleType("adsk")
    adsk.core = types.ModuleType("adsk.core")
    adsk.fusion = types.ModuleType("adsk.fusion")
    adsk.core.Application = Obj(get=lambda: Obj(activeProduct=design))
    adsk.core.ObjectCollection = Obj(create=lambda: Obj(add=lambda _: None))
    adsk.fusion.Design = Obj(cast=lambda d: d)
    adsk.core.Point3D = Obj(create=lambda x, y, z: Obj(x=x, y=y, z=z))
    adsk.core.Vector3D = Obj(create=lambda x, y, z: Obj(x=x, y=y, z=z))
    adsk.core.Matrix3D = Obj(create=_matriz)
    adsk.core.OrientedBoundingBox3D = Obj(create=_caixa_orientada)
    adsk.fusion.BooleanTypes = Obj(IntersectionBooleanType="intersecao")
    gerente = Obj(copy=lambda c: _Bloco(_caixa_de(c)), transform=_mover,
                  createBox=lambda obb: _Bloco(list(obb.caixa)),
                  booleanOperation=_intersecao)
    adsk.fusion.TemporaryBRepManager = Obj(get=lambda: gerente)

    ini = FUSION_API.index("## Validação (passo 1c)")
    bloco = re.search(r"```python\r?\n(.*?)```", FUSION_API[ini:], re.DOTALL).group(1)
    if curva:
        bloco = bloco.replace("CURVA = False", "CURVA = True")
    modulos = {"adsk": adsk, "adsk.core": adsk.core, "adsk.fusion": adsk.fusion}
    saida = io.StringIO()
    espaco = {}
    antes = {k: sys.modules.get(k) for k in modulos}
    sys.modules.update(modulos)
    try:
        exec(bloco, espaco)
        with contextlib.redirect_stdout(saida):
            espaco["run"](None)
    finally:
        for chave, valor in antes.items():
            if valor is None:
                sys.modules.pop(chave, None)
            else:
                sys.modules[chave] = valor
    return json.loads(saida.getvalue())


def _tem_erro(resultado, trecho):
    return any(trecho in e for e in resultado["erros"])


def test_validacao_aprova_peca_boa():
    resultado = _validar([
        _corpo("slot1_base", lado=3),
        _corpo("slot2_texto_1", z0=0.12, z1=0.204, cor="cor_#ffffff", x0=2),
    ])

    assert resultado["ok"] is True
    assert resultado["erros"] == []
    assert resultado["n_slots"] == 2
    assert resultado["total_mm"] == [30.0, 30.0, 2.04]
    assert resultado["apoio"] == {"slot1_base": 100, "slot2_texto_1": 100}
    assert resultado["base"] == {"area_mm2": 900.0, "lados_mm": [30.0, 30.0]}
    assert not any("sem apoio" in a or "base de" in a for a in resultado["avisos"])


@pytest.mark.parametrize("nome", ["Body1", "slot5_base", "slot0_x", "SLOT1_x", "slot1_"])
def test_validacao_recusa_nome_fora_do_contrato(nome):
    resultado = _validar([_corpo(nome)])

    assert resultado["ok"] is False
    assert _tem_erro(resultado, "fora do contrato")


def test_validacao_recusa_sem_parametro_camada():
    assert _tem_erro(_validar([_corpo("slot1_base")], camada=None), "camada ausente")


def test_validacao_recusa_duas_cores_no_slot():
    resultado = _validar([
        _corpo("slot1_a"),
        _corpo("slot1_b", cor="cor_#ffffff", x0=2),
    ])

    assert _tem_erro(resultado, "cores diferentes")


def test_validacao_recusa_corpo_em_subcomponente():
    resultado = _validar([_corpo("slot1_base")], extras=[_corpo("slot1_escondido")])

    assert _tem_erro(resultado, "subcomponente")


def test_validacao_recusa_cor_padrao_do_fusion():
    assert _tem_erro(_validar([_corpo("slot1_base", cor="Steel - Satin")]), "fora do padrão")


def test_validacao_aceita_prefixo_antigo():
    assert _validar([_corpo("slot1_base", cor="bubble_#112233")])["ok"] is True


def test_validacao_recusa_corpo_nao_solido():
    assert _tem_erro(_validar([_corpo("slot1_base", solido=False)]), "não sólido")


def test_validacao_recusa_peca_maior_que_o_limite():
    resultado = _validar([_corpo("slot1_a"), _corpo("slot1_b", x0=30)])

    assert _tem_erro(resultado, "não cabe")


def test_altura_fora_da_camada_e_erro_em_peca_plana():
    assert _tem_erro(_validar([_corpo("slot1_base", z1=0.1)]), "múltiplo da camada")


def test_altura_fora_da_camada_e_aviso_em_forma_curva():
    resultado = _validar([_corpo("slot1_vaso", z1=0.1)], curva=True)

    assert resultado["ok"] is True
    assert any("múltiplo da camada" in a for a in resultado["avisos"])


def test_validacao_recusa_volume_sobreposto():
    conflito = Obj(
        entityOne=Obj(name="slot1_a"),
        entityTwo=Obj(name="slot2_b"),
        interferenceBody=Obj(volume=0.5),
    )
    resultado = _validar(
        [_corpo("slot1_a"), _corpo("slot2_b", cor="cor_#ffffff")], interferencias=[conflito]
    )

    assert _tem_erro(resultado, "sobrepostos")


def test_validacao_recusa_design_vazio():
    assert _tem_erro(_validar([]), "sem corpos")


def test_validacao_avisa_aresta_de_baixo_sem_chanfro():
    resultado = _validar([_corpo("slot1_base", arestas=[_aresta_na_mesa(0.0)] * 4)])

    assert resultado["ok"] is True
    assert any("4 aresta(s) de baixo sem chanfro" in a for a in resultado["avisos"])


def test_validacao_aceita_aresta_de_baixo_chanfrada():
    resultado = _validar([_corpo("slot1_base", arestas=[_aresta_na_mesa(-0.707)] * 4)])

    assert not any("chanfro" in a for a in resultado["avisos"])


def test_validacao_avisa_troca_por_regiao_em_pecas_separadas():
    resultado = _validar([
        _corpo("slot1_caixa", z1=0.48),
        _corpo("slot2_tampa", z1=0.24, cor="cor_#ffffff", x0=2),
    ])

    assert resultado["ok"] is True
    assert resultado["trocas_por_regiao"] == {"slot1 x slot2": 20}
    assert any("troca por região em 20 camadas" in a for a in resultado["avisos"])


def test_validacao_nao_avisa_troca_com_um_slot_so():
    resultado = _validar([_corpo("slot1_caixa", z1=0.48), _corpo("slot1_tampa", z1=0.24, x0=2)])

    assert resultado["trocas_por_regiao"] == {}


def test_validacao_nao_avisa_relevo_em_cima_da_base():
    resultado = _validar([
        _corpo("slot1_base", z1=0.3),
        _corpo("slot2_texto_1", z0=0.3, z1=0.384, cor="cor_#ffffff"),
    ])

    assert resultado["trocas_por_regiao"] == {}


def test_validacao_conta_camadas_por_faixa_de_cor():
    resultado = _validar([
        _corpo("slot1_base"),
        _corpo("slot2_texto_1", z0=0.12, z1=0.204, cor="cor_#ffffff"),
    ])

    assert resultado["camadas"] == 17
    assert resultado["camadas_multicor"] == 0
    assert resultado["trocas_estimadas"] == 1
    assert resultado["faixas_z"] == {"slot1": [[0.0, 1.2]], "slot2": [[1.2, 2.04]]}
    assert resultado["sugestoes"] == []
    assert not any("mais de uma cor" in a for a in resultado["avisos"])


def test_validacao_conta_camadas_multicor_das_pecas_separadas():
    resultado = _validar([
        _corpo("slot1_caixa", z1=0.48),
        _corpo("slot2_tampa", z1=0.24, cor="cor_#ffffff", x0=2),
    ])

    assert resultado["camadas"] == 40
    assert resultado["camadas_multicor"] == 20
    assert resultado["trocas_estimadas"] == 20
    assert any("20 de 40 camadas com mais de uma cor" in a for a in resultado["avisos"])
    assert resultado["sugestoes"] == []  # o aviso de troca por região já diz o que fazer


def test_validacao_junta_faixas_do_mesmo_slot():
    resultado = _validar([
        _corpo("slot1_a", z1=0.12),
        _corpo("slot1_b", z0=0.12, z1=0.24),
        _corpo("slot1_c", z0=0.36, z1=0.48),
    ])

    assert resultado["faixas_z"] == {"slot1": [[0.0, 2.4], [3.6, 4.8]]}
    assert resultado["camadas"] == 40
    assert resultado["trocas_estimadas"] == 0


def test_validacao_conta_trocas_com_tres_cores_na_camada():
    resultado = _validar([
        _corpo("slot1_a", z1=0.12),
        _corpo("slot2_b", z1=0.12, cor="cor_#ffffff", x0=2),
        _corpo("slot3_c", z1=0.12, cor="cor_#ff0000", x0=4),
    ])

    assert resultado["camadas_multicor"] == 10
    assert resultado["trocas_estimadas"] == 20


def test_validacao_sugere_subir_o_texto_que_comeca_dentro_da_base():
    resultado = _validar([
        _corpo("slot1_base", z1=0.3),
        _corpo("slot2_texto_1", z0=0.18, z1=0.384, cor="cor_#ffffff"),
        _corpo("slot2_texto_2", z0=0.18, z1=0.384, cor="cor_#ffffff"),
    ])

    assert resultado["camadas_multicor"] == 10
    assert resultado["trocas_estimadas"] == 11  # 10 dentro das camadas + a da faixa final
    assert resultado["sugestoes"] == [
        "slot2 começa 10 camada(s) abaixo do topo do slot1: comece em z = 3.0 mm "
        "(por cima) e corte essas trocas"
    ]


def test_validacao_nao_sugere_subir_cor_embutida_rente():
    resultado = _validar([
        _corpo("slot1_base", z1=0.3),
        _corpo("slot2_texto_1", z0=0.24, z1=0.3, cor="cor_#ffffff"),
    ])

    assert resultado["camadas_multicor"] == 5
    assert not any("abaixo do topo" in s for s in resultado["sugestoes"])
    assert any("faixa de z própria" in s for s in resultado["sugestoes"])


def test_validacao_sugere_juntar_slots_da_mesma_cor():
    resultado = _validar([
        _corpo("slot1_base"),
        _corpo("slot2_texto_1", z0=0.12, z1=0.204),
    ])

    assert resultado["sugestoes"] == ["slot1, slot2 com a mesma cor #112233: junte num slot só"]


def test_validacao_sugere_faixas_para_cores_lado_a_lado():
    resultado = _validar([
        _corpo("slot1_esquerda", z1=0.24),
        _corpo("slot2_direita", z1=0.24, cor="cor_#ffffff", x0=1),
    ])

    assert resultado["trocas_por_regiao"] == {}
    assert resultado["camadas_multicor"] == 20
    assert any("faixa de z própria" in s for s in resultado["sugestoes"])


# face na mesa (F2, #58): a cor embutida começa em z = 0, ao lado da base
def _aresta_em(x0, y0, x1, y1, nz_lado=0.0):
    """Aresta em z = 0 com a caixa dada (cm) entre o fundo e a face do lado."""
    caixa = Obj(minPoint=_ponto(x0, y0, 0), maxPoint=_ponto(x1, y1, 0))
    return Obj(boundingBox=caixa, faces=[_face(-1.0), _face(nz_lado)])


def _caixa(nome, x0, y0, x1, y1, z1, cor="cor_#112233", arestas=()):
    return Obj(name=nome, edges=list(arestas), isSolid=True, volume=1.0,
               faces=_faces_da_caixa(x0, y0, 0, x1, y1, z1),
               appearance=Obj(name=cor),
               boundingBox=Obj(minPoint=_ponto(x0, y0, 0), maxPoint=_ponto(x1, y1, z1)))


def _placa_virada(chanfro_fora=-0.707):
    """Base 4 × 2 cm com 25 camadas, chanfrada por fora, e duas letras embutidas de 4
    camadas a partir de z = 0; o rebaixo da base repete o contorno de cada letra."""
    letras = [(0.5, 0.5, 1.2, 1.5), (1.5, 0.5, 2.2, 1.5)]
    rebaixo = [_aresta_em(x0, y0, x1, y0) for x0, y0, x1, _ in letras]
    base = _caixa("slot1_base", 0, 0, 4, 2, 0.3,
                  arestas=[_aresta_em(0, 0, 4, 0, chanfro_fora), *rebaixo])
    corpos = [base]
    for i, (x0, y0, x1, y1) in enumerate(letras):
        corpos.append(_caixa(f"slot2_texto_{i + 1}", x0, y0, x1, y1, 0.048, cor="cor_#ffffff",
                             arestas=[_aresta_em(x0, y0, x1, y0), _aresta_em(x0, y1, x1, y1)]))
    return corpos


def test_validacao_aceita_cor_embutida_na_mesa():
    resultado = _validar(_placa_virada())

    assert resultado["ok"] is True
    assert resultado["erros"] == []
    assert resultado["faixas_z"] == {"slot1": [[0.0, 3.0]], "slot2": [[0.0, 0.48]]}
    assert resultado["camadas_multicor"] == 4
    assert not any("sem chanfro" in a for a in resultado["avisos"])
    assert not any("abaixo do topo" in s for s in resultado["sugestoes"])


def test_validacao_na_mesa_ainda_avisa_borda_de_fora_sem_chanfro():
    resultado = _validar(_placa_virada(chanfro_fora=0.0))

    assert any("slot1_base: 1 aresta(s) de baixo sem chanfro" in a
               for a in resultado["avisos"])
    assert not any("slot2_texto" in a and "sem chanfro" in a for a in resultado["avisos"])


# apoio (D4, #53): corpo acima da mesa precisa estar sobre outro corpo
def _letra_sobre_placa(x0, y0=0.5):
    """Placa de 4 × 4 cm com 25 camadas e uma letra de 1 × 1 cm por cima."""
    return [_corpo("slot1_base", z1=0.3, lado=4),
            _corpo("slot2_texto_1", z0=0.3, z1=0.348, cor="cor_#ffffff", x0=x0, y0=y0)]


def test_validacao_mede_apoio_da_letra_toda_sobre_a_placa():
    resultado = _validar(_letra_sobre_placa(1.5))

    assert resultado["ok"] is True
    assert resultado["apoio"] == {"slot1_base": 100, "slot2_texto_1": 100}


def test_validacao_avisa_letra_com_um_pedaco_fora_da_placa():
    resultado = _validar(_letra_sobre_placa(1.5, y0=3.2))   # 80% sobre a placa

    assert resultado["ok"] is True
    assert resultado["apoio"]["slot2_texto_1"] == 80
    assert any("slot2_texto_1: 20% do fundo sem apoio a 3.00 mm da mesa" in a
               for a in resultado["avisos"])


def test_validacao_recusa_letra_metade_fora_da_placa():
    resultado = _validar(_letra_sobre_placa(3.6))   # 40% sobre a placa

    assert resultado["ok"] is False
    assert resultado["apoio"]["slot2_texto_1"] == 40
    assert _tem_erro(resultado, "slot2_texto_1: 60% do fundo sem apoio")


def test_validacao_recusa_letra_flutuando():
    resultado = _validar(_letra_sobre_placa(6.0))

    assert resultado["apoio"]["slot2_texto_1"] == 0
    assert _tem_erro(resultado, "slot2_texto_1: 100% do fundo sem apoio")


def test_validacao_soma_o_apoio_de_dois_corpos_de_baixo():
    corpos = [_corpo("slot1_base", z1=0.3, lado=1), _corpo("slot1_base_2", z1=0.3, x0=1, lado=1),
              _corpo("slot2_ponte", z0=0.3, z1=0.348, cor="cor_#ffffff", x0=0.5)]

    resultado = _validar(corpos)

    assert resultado["apoio"]["slot2_ponte"] == 100
    assert resultado["ok"] is True


def test_validacao_aceita_cor_embutida_na_mesa_sem_aviso_de_apoio_nem_base():
    resultado = _validar(_placa_virada())

    assert set(resultado["apoio"].values()) == {100}
    assert resultado["base"]["lados_mm"] == [40.0, 20.0]
    assert not any("sem apoio" in a or "base de" in a or "toca a mesa" in a
                   for a in resultado["avisos"])


def test_validacao_avisa_base_pequena():
    resultado = _validar([_corpo("slot1_base", z1=0.24)])   # 10 × 10 mm

    assert any(a.startswith("base de 10 × 10 mm (100 mm²)") for a in resultado["avisos"])


def test_texto_do_apoio_e_limites_iguais_aos_do_validar():
    """O bloco 1c roda sozinho no Fusion: copia limites e texto de agrupar_3mf."""
    for nome in ("APOIO_AVISO", "APOIO_ERRO", "BASE_MIN_MM"):
        m = re.search(rf"^{nome} = ([\d.]+)$", FUSION_API, re.MULTILINE)
        assert m, f"{nome} sumiu de fusion-api.md"
        assert float(m.group(1)) == getattr(ag, nome)
    resultado = _validar(_letra_sobre_placa(3.6))
    esperado = ag.problema_apoio(2, "slot2_texto_1", 0.4, 3.0)
    assert esperado["nivel"] == "erro"
    assert esperado["msg"] in resultado["erros"]
    base = ag.problemas_da_base({"area_mm2": 100.0, "lados_mm": [10.0, 10.0],
                                 "altura_mm": 2.4})
    assert base[0]["msg"] in _validar([_corpo("slot1_base", z1=0.24)])["avisos"]
