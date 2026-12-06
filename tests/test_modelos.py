"""Esqueleto das peças-base de `modelos/`.

Os scripts usam a API do Fusion (`adsk`), então aqui só dá para conferir a forma:
compila, importa o que usa, segue o contrato de corpos e de camada, e está na
tabela do README da pasta. Rodar de verdade é no Fusion, antes do commit.
"""

import ast
import re

import agrupar_3mf as ag
import pytest
from conftest import SKILL, modulos_sem_import

MODELOS = SKILL / "modelos"
ARQUIVOS = sorted(MODELOS.glob("*.py"))
LEIA = (MODELOS / "README.md").read_text(encoding="utf-8")


def _codigo(arquivo):
    return arquivo.read_text(encoding="utf-8")


def _nomes_de_corpo(codigo):
    """Literais (ou f-strings, sem a parte variável) atribuídos a `<algo>.name`."""
    nomes = []
    for no in ast.walk(ast.parse(codigo)):
        if not isinstance(no, ast.Assign):
            continue
        alvo = no.targets[0]
        if not (isinstance(alvo, ast.Attribute) and alvo.attr == "name"):
            continue
        valor = no.value
        if isinstance(valor, ast.Constant):
            nomes.append(valor.value)
        elif isinstance(valor, ast.JoinedStr):
            nomes.append("".join(
                p.value if isinstance(p, ast.Constant) else "1" for p in valor.values))
    return nomes


def test_existem_modelos():
    assert len(ARQUIVOS) >= 5


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_compila_e_define_run(arquivo):
    arvore = ast.parse(_codigo(arquivo))
    funcoes = {no.name for no in arvore.body if isinstance(no, ast.FunctionDef)}
    assert "run" in funcoes
    assert ast.get_docstring(arvore), "docstring com slots e uso"


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_importa_o_que_usa(arquivo):
    assert modulos_sem_import(_codigo(arquivo)) == []


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_parametros_ficam_num_bloco_no_topo(arquivo):
    linhas = _codigo(arquivo).splitlines()
    marcas = [i for i, linha in enumerate(linhas) if linha.startswith("# ---")]
    assert len(marcas) == 2, "bloco de parâmetros entre duas linhas '# ---'"
    run = next(i for i, linha in enumerate(linhas) if linha.startswith("def run("))
    assert marcas[1] < run


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_corpos_seguem_o_contrato(arquivo):
    nomes = _nomes_de_corpo(_codigo(arquivo))
    assert nomes, "nenhum corpo nomeado"
    for nome in nomes:
        nome = nome.replace("{slot_texto}", "3")
        m = ag.RE_SLOT.match(nome)
        assert m and 1 <= int(m.group(1)) <= ag.MAX_SLOTS, nome


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_alturas_sao_multiplos_da_camada(arquivo):
    codigo = _codigo(arquivo)
    assert "up.add('camada', VI.createByString(f'{CAMADA} mm')" in codigo
    assert re.search(r"^CAMADA = 0\.12$", codigo, re.MULTILINE)
    for nome, expr in re.findall(r"up\.add\('(\w+)', VI\.createByString\(f?'([^']+)'\)", codigo):
        if nome in ("camada", "folga"):
            continue
        assert "* camada" in expr, f"{nome} = {expr}"


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_nao_exporta_nem_salva(arquivo):
    codigo = _codigo(arquivo)
    for proibido in ("exportManager", "saveAs", ".save(", "sendToPrintUtility"):
        assert proibido not in codigo


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_enquadra_a_vista(arquivo):
    assert "app.activeViewport.fit()" in _codigo(arquivo)


def _funcao(codigo, nome):
    """Código-fonte de uma função de topo do módulo."""
    arvore = ast.parse(codigo)
    no = next(n for n in arvore.body if isinstance(n, ast.FunctionDef) and n.name == nome)
    return ast.get_source_segment(codigo, no)


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_usa_o_kit(arquivo):
    codigo = _codigo(arquivo)
    assert "kit = carregar_kit()" in codigo
    assert re.search(r"^HELPERS = r'<pasta da skill>/helpers'", codigo, re.MULTILINE)
    definidas = {no.name for no in ast.walk(ast.parse(codigo)) if isinstance(no, ast.FunctionDef)}
    for repetida in ("colorir", "texto_que_cabe", "cm", "arestas_verticais"):
        assert repetida not in definidas, f"{repetida} vive em helpers/fusion_kit.py"


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_carregar_kit_igual_ao_de_todos(arquivo):
    assert _funcao(_codigo(arquivo), "carregar_kit") == \
        _funcao(_codigo(ARQUIVOS[0]), "carregar_kit")


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_so_chama_o_que_o_kit_tem(arquivo):
    import fusion_kit

    chamadas = set(re.findall(r"\bkit\.(\w+)", _codigo(arquivo)))
    assert chamadas
    assert chamadas <= set(dir(fusion_kit)), chamadas - set(dir(fusion_kit))


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_chamadas_ao_kit_batem_com_a_assinatura(arquivo):
    """Mudou a assinatura no kit, todo modelo que chama tem de acompanhar."""
    import inspect

    import fusion_kit

    for no in ast.walk(ast.parse(_codigo(arquivo))):
        if not (isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute)
                and isinstance(no.func.value, ast.Name) and no.func.value.id == "kit"):
            continue
        assinatura = inspect.signature(getattr(fusion_kit, no.func.attr))
        try:
            assinatura.bind(*no.args, **{k.arg: None for k in no.keywords})
        except TypeError as erro:
            pytest.fail(f"linha {no.lineno}: kit.{no.func.attr}(...) {erro}")


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_texto_que_cabe_devolve_dict(arquivo):
    """`kit.texto_que_cabe()` devolve um dict: desempacotar em tupla quebra no Fusion."""
    for no in ast.walk(ast.parse(_codigo(arquivo))):
        if (isinstance(no, ast.Assign) and isinstance(no.targets[0], ast.Tuple)
                and isinstance(no.value, ast.Call)
                and getattr(no.value.func, "attr", None) == "texto_que_cabe"):
            pytest.fail(f"linha {no.lineno}: resultado de texto_que_cabe desempacotado")


def test_readme_lista_exatamente_os_modelos():
    citados = set(re.findall(r"^\| `(\w+\.py)` \|", LEIA, re.MULTILINE))
    assert citados == {a.name for a in ARQUIVOS}


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_chanfra_a_aresta_de_baixo(arquivo):
    codigo = _codigo(arquivo)
    assert re.search(r"^CHANFRO_BASE = [\d.]+", codigo, re.MULTILINE), "parâmetro CHANFRO_BASE"
    assert "kit.chanfro_base(" in codigo
    assert "chamferFeatures" not in codigo, "chanfro de base vem do kit"


# vaso: a borda de cima é da #67 (perfil arredondado), não do acabamento_topo
SEM_ACABAMENTO_TOPO = {"vaso.py"}


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_com_acabamento_topo_chama_o_kit(arquivo):
    codigo = _codigo(arquivo)
    if arquivo.name in SEM_ACABAMENTO_TOPO and "ACABAMENTO_TOPO" not in codigo:
        pytest.skip("borda de cima tratada em outra issue")
    modo = re.search(r"^ACABAMENTO_TOPO = '(\w+)'", codigo, re.MULTILINE)
    assert modo, "parâmetro ACABAMENTO_TOPO no bloco do topo"
    assert re.search(r"^ACABAMENTO_MM = [\d.]+", codigo, re.MULTILINE), "parâmetro ACABAMENTO_MM"
    assert "kit.acabamento_topo(" in codigo
    run = _funcao(codigo, "run")
    depois = run.split("kit.acabamento_topo(", 1)[1]
    assert "filletFeatures" not in depois, "acabamento de topo vem do kit"
    if "kit.texto_que_cabe(" in run:   # antes do relevo, senão ele fica sobre a curva
        assert "kit.plano_em(" in depois and "kit.texto_que_cabe(" in depois


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_acabamento_padrao_cabe_na_margem(arquivo):
    """Com os parâmetros padrão, `checar_acabamento` aceita cada chamada do modelo.

    Argumento que depende de variável local de `run` (parede, espessura) fica de fora:
    esse o Fusion confere ao rodar.
    """
    import fusion_kit

    codigo = _codigo(arquivo)
    if "kit.acabamento_topo(" not in codigo:
        pytest.skip("sem acabamento de topo")
    arvore = ast.parse(codigo)
    nomes = {}
    for no in arvore.body:
        if isinstance(no, ast.Assign) and isinstance(no.targets[0], ast.Name):
            try:
                nomes[no.targets[0].id] = ast.literal_eval(no.value)
            except ValueError:
                pass

    def valor(expr):
        try:
            return eval(compile(ast.Expression(expr), arquivo.name, "eval"), {}, dict(nomes))
        except NameError:
            return None

    for no in ast.walk(arvore):
        if (isinstance(no, ast.Call) and getattr(no.func, "attr", None) == "acabamento_topo"):
            modo, mm, margem, espessura = (valor(a) for a in no.args[1:5])
            fusion_kit.checar_acabamento(modo, mm, margem, espessura)


# modelos planos com segunda cor: escolhem relevo ou cor embutida rente (#56)
COM_ESTILO_COR = {"chaveiro.py", "chaveiro_contorno.py", "placa_texto.py", "porta_copo.py",
                  "tag_nome.py", "plaquinha_mesa.py"}


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_com_estilo_cor_chama_embutir(arquivo):
    import fusion_kit

    codigo = _codigo(arquivo)
    estilo = re.search(r"^ESTILO_COR = '(\w+)'", codigo, re.MULTILINE)
    if arquivo.name not in COM_ESTILO_COR and not estilo:
        pytest.skip("sem segunda cor plana")
    assert estilo, "parâmetro ESTILO_COR no bloco do topo"
    padrao = "embutido" if arquivo.name == "porta_copo.py" else "relevo"
    assert estilo.group(1) == padrao, "porta-copo liso por padrão (#57); o resto, relevo"
    camadas = re.search(r"^EMBUTIDO_CAMADAS = (\d+)", codigo, re.MULTILINE)
    assert camadas, "parâmetro EMBUTIDO_CAMADAS"
    fusion_kit.profundidade_embutido(int(camadas.group(1)))
    assert ("kit.estilo_embutido(ESTILO_COR)" in codigo
            or "estilo = kit.estilo_da_face(ESTILO_COR, FACE_NA_MESA)" in codigo)
    run = _funcao(codigo, "run")
    embutir = re.compile(r"kit\.embutir(_grupos)?\(")   # _grupos: desenho importado (#74)
    assert embutir.search(run)
    # o fillet do topo vem antes: o embutido não pode cair em cima da curva
    assert embutir.search(run.split("kit.acabamento_topo(", 1)[1])


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_com_estilo_cor_imprime_face_na_mesa(arquivo):
    """F2 (#58): FACE_NA_MESA desligado por padrão; ligado, o kit troca chanfro e
    acabamento de face, força a cor embutida e vira a peça no fim."""
    codigo = _codigo(arquivo)
    if arquivo.name not in COM_ESTILO_COR:
        pytest.skip("sem segunda cor plana")
    assert re.search(r"^FACE_NA_MESA = False", codigo, re.MULTILINE)
    run = _funcao(codigo, "run")
    assert "estilo = kit.estilo_da_face(ESTILO_COR, FACE_NA_MESA)" in run
    depois = run.split("kit.estilo_da_face(", 1)[1].split("\n", 1)[1]
    for velho in ("estilo_embutido(ESTILO_COR)", "ESTILO_COR ==", "estilo_cor=ESTILO_COR"):
        assert velho not in depois, "depois do estilo efetivo, só `estilo`"
    assert re.search(r"kit\.chanfro_base\([^)]*FACE_NA_MESA, \w+\)", run)
    assert re.search(r"kit\.acabamento_topo\([^)]*FACE_NA_MESA\)", run)
    assert "kit.face_na_mesa(root" in run
    # vira por último: depois do embutido, com os corpos já nomeados e coloridos
    assert run.rindex("kit.embutir(") < run.index("kit.face_na_mesa(root")
    assert "face_na_mesa=FACE_NA_MESA" in run
    assert "aviso_face=kit.aviso_face_na_mesa(FACE_NA_MESA, FONTE," in run


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_com_texto_devolve_traco_e_aviso(arquivo):
    codigo = _codigo(arquivo)
    if "kit.texto_que_cabe(" not in codigo:
        pytest.skip("sem texto")
    assert "traco_texto_mm=" in codigo and "aviso_texto=" in codigo


@pytest.mark.parametrize("arquivo", ARQUIVOS, ids=lambda a: a.name)
def test_modelo_com_texto_confere_o_contraste(arquivo):
    """Todo modelo com texto devolve o contraste com a cor de apoio, e o padrão se lê."""
    import fusion_kit
    codigo = _codigo(arquivo)
    if "kit.texto_que_cabe(" not in codigo and "kit.texto_em_arco(" not in codigo:
        pytest.skip("sem texto")
    assert "contraste_texto=" in codigo
    chamadas = re.findall(r"kit\.aviso_contraste\((\w+), (\w+)\)", codigo)
    assert chamadas, "aviso_contraste=kit.aviso_contraste(cor_texto, cor_apoio)"
    for texto, apoio in chamadas:
        cores = {n: re.search(rf"^{n} = '(#[0-9a-fA-F]{{6}})'", codigo, re.MULTILINE)
                 for n in (texto, apoio)}
        if all(cores.values()):
            assert fusion_kit.aviso_contraste(cores[texto][1], cores[apoio][1]) is None


def test_placa_tem_contorno_desligado_por_padrao():
    codigo = _codigo(MODELOS / "placa_texto.py")
    assert re.search(r"^CONTORNO_MM = 0\.0", codigo, re.MULTILINE)
    assert "kit.contorno_texto(" in codigo


def test_porta_copo_apoia_o_copo_na_borda_e_nao_no_texto():
    codigo = _codigo(MODELOS / "porta_copo.py")

    def valor(nome):
        return int(re.search(rf"^{nome} = (\d+)", codigo, re.MULTILINE).group(1))

    assert valor("BORDA_CAMADAS") - valor("TEXTO_CAMADAS") >= valor("FOLGA_COPO_CAMADAS")
    assert "apoio_copo='anel'" in codigo


def test_porta_copo_sem_arco_por_padrao():
    """Texto em arco (#66) é opcional: o padrão continua o porta-copo de antes."""
    codigo = _codigo(MODELOS / "porta_copo.py")
    assert re.search(r"^TEXTO_ARCO = ''", codigo, re.MULTILINE)
    assert "kit.texto_em_arco(" in codigo


@pytest.mark.parametrize("nome", ["caixa_tampa.py", "organizador_gaveta.py"])
def test_canto_interno_arredondado_por_padrao(nome):
    """A2 (#63): fillet vertical de fora antes do shell, fundo arredondado depois."""
    import fusion_kit

    codigo = _codigo(MODELOS / nome)

    def valor(nome_param):
        return float(re.search(rf"^{nome_param} = ([\d.]+)", codigo, re.MULTILINE).group(1))

    parede = valor("PAREDE_CAMADAS") * 0.12
    menor = min(valor("COMPRIMENTO"), valor("LARGURA"))
    dentro = fusion_kit.checar_raio_canto(valor("RAIO_CANTO"), parede, menor)
    assert dentro > 0
    assert fusion_kit.checar_raio_fundo(valor("RAIO_FUNDO"), dentro) > 0
    run = _funcao(codigo, "run")
    assert run.index("kit.fillet_cantos(") < run.index("shellFeatures.add(")
    assert run.index("shellFeatures.add(") < run.index("kit.fillet_interno(")
    assert run.index("kit.fillet_interno(") < run.index("kit.acabamento_topo(")


def test_aba_da_tampa_segue_o_canto_de_dentro_menos_a_folga():
    run = _funcao(_codigo(MODELOS / "caixa_tampa.py"), "run")
    assert "raio_aba = max(0.0, raio_dentro - FOLGA)" in run
    assert run.count("kit.retangulo_arredondado(sk3,") == 2


def test_vaso_liso_por_padrao_e_textura_valida():
    """Textura (#73) é opcional: o padrão continua o vaso liso de antes."""
    import fusion_kit

    codigo = _codigo(MODELOS / "vaso.py")
    assert re.search(r"^TEXTURA = 'lisa'", codigo, re.MULTILINE)
    assert "lisa" in fusion_kit.TEXTURAS_VASO
    for chamada in ("kit.medidas_nervuras(", "kit.nervuras(", "kit.secoes_facetado(",
                    "kit.facetado("):
        assert chamada in codigo


def test_organizador_fundo_inteiro_por_padrao_e_grade_por_ultimo():
    """Grade depois do chanfro e do acabamento: antes, eles percorrem 1000 arestas a mais."""
    codigo = _codigo(MODELOS / "organizador_gaveta.py")
    assert re.search(r"^FUNDO_VAZADO = False", codigo, re.MULTILINE)
    run = _funcao(codigo, "run")
    assert run.index("kit.chanfro_base(") < run.index("kit.grade_hex(")
    assert run.index("kit.acabamento_topo(") < run.index("kit.grade_hex(")


def test_texturas_padrao_passam_nas_regras_do_kit():
    """Nervura, canal, facetado e grade com os números do bloco de parâmetros."""
    import fusion_kit

    vaso = _codigo(MODELOS / "vaso.py")
    org = _codigo(MODELOS / "organizador_gaveta.py")

    def valor(codigo, nome):
        return ast.literal_eval(re.search(rf"^{nome} = ([^#\n]+)", codigo, re.MULTILINE)
                                .group(1).strip())

    raio, parede = valor(vaso, "RAIO_BASE"), valor(vaso, "PAREDE")
    for modo in ("relevo", "canal"):
        fusion_kit.medidas_nervuras(valor(vaso, "NERVURAS"), valor(vaso, "NERVURA_LARGURA"),
                                    valor(vaso, "NERVURA_PROF"), raio, parede, modo)
    fusion_kit.secoes_facetado(raio, 4.0, valor(vaso, "RAIO_TOPO"), 78.0,
                               valor(vaso, "FACETAS"), parede)
    p = valor(org, "PAREDE_CAMADAS") * 0.12
    c, lg = valor(org, "COMPRIMENTO") / 2 - p, valor(org, "LARGURA") / 2 - p
    fusion_kit.medidas_grade_hex(2 * c / valor(org, "COLUNAS") - p,
                                 2 * lg / valor(org, "LINHAS") - p,
                                 valor(org, "FURO_HEX"), valor(org, "BARRA_HEX"),
                                 max(fusion_kit.MARGEM_HEX,
                                     valor(org, "RAIO_FUNDO") + fusion_kit.PAREDE_AVISO_MM))


def _param(codigo, nome):
    """Valor de `nome` no bloco de parâmetros (a docstring cita os nomes no começo da linha)."""
    bloco = codigo.split("\n# ---", 1)[1]
    return ast.literal_eval(re.search(rf"^{nome} = ([^#\n]+)", bloco, re.MULTILINE)
                            .group(1).strip())


def test_medalha_ima_embutido_com_pausa_por_padrao():
    """#71: o ímã cabe na espessura padrão e a pausa vai no JSON."""
    import fusion_kit

    codigo = _codigo(MODELOS / "medalha.py")
    m = fusion_kit.medidas_ima(_param(codigo, "IMA"), _param(codigo, "BASE_CAMADAS") * 0.12,
                               _param(codigo, "IMA_MODO"), _param(codigo, "IMA_PISO_CAMADAS"))
    assert m["pausa_camada"]
    assert "kit.bolsao_ima(" in codigo and "kit.texto_em_arco(" in codigo
    assert "pausa_camada=" in codigo and "mensagem_ima=" in codigo
    run = _funcao(codigo, "run")
    assert run.index("kit.bolsao_ima(") < run.index("kit.chanfro_base(")


def test_letreiro_impresso_deitado_e_recusa_pedaco_solto():
    codigo = _codigo(MODELOS / "letreiro_pe.py")
    assert _param(codigo, "MODO") in ("bolo", "mesa")
    assert "lumps.count" in codigo, "pingo e acento soltos param com erro"
    assert "addSimple(texto['texto'], VI.createByString('espessura'), NB)" in codigo


def test_plaquinha_reclinada_ate_45_graus_e_duas_linhas():
    codigo = _codigo(MODELOS / "plaquinha_mesa.py")
    assert 0 < _param(codigo, "ANGULO") <= 45
    assert "\n" in _param(codigo, "TEXTO")


def test_lacunas_da_f11_ligadas_por_padrao():
    """Chaveta e passagem de cabo saem por padrão; empilhar é opção (rebaixa divisórias)."""
    assert _param(_codigo(MODELOS / "engrenagem.py"), "CHAVETA")[0] > 0
    assert _param(_codigo(MODELOS / "suporte_celular.py"), "CABO") > 0
    assert _param(_codigo(MODELOS / "organizador_gaveta.py"), "EMPILHAVEL") is False


def test_vaso_reto_por_padrao_e_spline_da_issue_passa_no_balanco():
    """F6 (#68): spline, torção e modo vaso são opcionais; o padrão segue o vaso de antes."""
    import fusion_kit

    codigo = _codigo(MODELOS / "vaso.py")

    def valor(nome):
        return ast.literal_eval(re.search(rf"^{nome} = ([^#\n]+)", codigo, re.MULTILINE)
                                .group(1).strip())

    assert valor("PERFIL") == "reto" and valor("PERFIL") in fusion_kit.PERFIS_VASO
    assert valor("TORCAO_GRAUS") == 0 and valor("MODO_VASO") is False
    raios = valor("RAIOS")
    altura = valor("ALTURA_CAMADAS") * 0.12
    pts = fusion_kit.spline_natural(raios, fusion_kit.alturas_dos_raios(len(raios), 4.0,
                                                                        altura - 0.8))
    fusion_kit.checar_balanco_curva(pts)
    fusion_kit.secoes_torcidas([p for p in pts if p[1] <= altura - 2.4], valor("FACETAS"),
                               valor("PAREDE"), 45.0)
    for chamada in ("sketchFittedSplines.add(", "kit.amostrar_curva(", "kit.secoes_torcidas(",
                    "kit.checar_balanco_curva(", "spiral_mode"):
        assert chamada in codigo


def test_logo_relevo_so_importa_o_arquivo_do_usuario():
    """F7 (#74): o modelo importa o SVG/DXF do usuário, nunca traz um desenho embutido."""
    codigo = _codigo(MODELOS / "logo_relevo.py")
    assert _param(codigo, "ARQUIVO").startswith("<"), "marcador: o agente troca pelo arquivo"
    assert _param(codigo, "ESTILO_COR") == "relevo"
    assert _param(codigo, "UMA_COR") is False and _param(codigo, "CORES") == {}
    run = _funcao(codigo, "run")
    # para antes de abrir documento se ARQUIVO não foi trocado ou não existe
    assert run.index("ARQUIVO.startswith('<')") < run.index("kit.documento_novo()")
    assert run.index("os.path.isfile(ARQUIVO)") < run.index("kit.documento_novo()")
    assert "kit.importar_desenho(" in run and "kit.slots_dos_grupos(" in run
    assert "kit.extrudar_grupos(" in run and "kit.embutir_grupos(" in run
    assert "desenho['nivel_traco'] == 'erro'" in run
    assert "<svg" not in codigo.lower(), "o modelo não carrega desenho próprio"
