# Blender — receitas testadas

Para forma orgânica ou estilizada (caso B de `limites.md`). Medida exata, rosca e
encaixe vão para o Fusion: aqui é malha, sem parâmetros.

Tudo rodado no Blender 5.2.3 LTS, com `--background`, e fatiado de ponta a ponta.

---

## Duas formas de rodar

**Com o MCP oficial do Blender Lab** (Blender 5.1+): `execute_blender_code` roda o
script, e `get_objects_summary` prova que a conexão está de pé. Dá para capturar a
tela com `get_screenshot_of_area_as_image`. Instalação em `agentes.md`.

**Só com terminal:** grave o script e rode, sem janela:

```
blender.exe --background --factory-startup --python-exit-code 1 --python peca.py
```

O caminho do Blender vem de `scripts/detectar_modeladores.py`. O script salva o
`.blend`, e o usuário abre esse arquivo para ver a peça.

---

## A peça é um script

Malha não tem histórico paramétrico. Por isso a peça é **um script rerodável, com
os parâmetros no topo**. Ajuste é mudar o número e rodar de novo, do começo:
`preparar_cena()` apaga tudo. Guarde o script ao lado do `.blend`.

```python
import sys
sys.path.insert(0, r"<pasta da skill>/helpers")

import bpy
import blender_3mf as b

CAMADA = 0.12
RAIO = 15.0
COR_CORPO = "#e8b647"
COR_OLHO = "#222222"

b.preparar_cena()
corpo = b.esfera("slot1_corpo", RAIO, (0, 0, RAIO), COR_CORPO, (1, 0.8, 1))
```

`preparar_cena()` deixa a cena em milímetros: 1 unidade vale 1 mm. `b.esfera()` é
uma icosfera; `sub` baixo dá o visual low-poly. As outras formas estão em
[Primitivas](#primitivas).

---

## Contrato

O mesmo do Fusion, porque o resto do fluxo depende dele:

- **Cada cor é um objeto**, com nome `slotN_descricao`, N de 1 a 4.
- **Material `cor_#rrggbb`**, com `b.colorir(objeto, "#e8b647")`. A cor do arquivo
  vem do nome do material.
- Objetos do mesmo `slotN_` podem se sobrepor: viram cascas da mesma cor.
- **Cores diferentes não se sobrepõem.** Encostar pode; dividir volume é defeito.

Malha fechada é obrigação do slicer. Primitivas fechadas e modificadores booleanos
costumam manter isso; extrusão solta e face apagada, não.

---

## Encaixar uma cor em outra

Olho na cabeça sobrepõe volume, e a validação recusa. Recorte com booleana no corpo
que recebe o encaixe:

```python
cabeca = b.esfera("slot1_cabeca", 9, (12, 0, 25), COR_CORPO)
olho = b.esfera("slot2_olho", 2, (19, 4, 27), COR_OLHO, sub=2)
recorte = cabeca.modifiers.new("olho", "BOOLEAN")
recorte.operation = "DIFFERENCE"
recorte.object = olho
```

---

## Base plana

Esfera, cápsula e toro tocam a mesa num ponto ou numa faixa fina, e descolam.
`validar()` mede a área de contato (faces viradas para baixo a menos de meia camada do
ponto mais baixo, a mesma conta do `scripts/validar.py`) e avisa quando a base fica
menor que 15 × 15 mm ou quando a peça é alta demais para a base. Corrija recortando
a parte de baixo:

```python
corpo = b.esfera("slot1_corpo", 15, (0, 0, 15), COR_CORPO)
corte = b.aplainar_base(corpo)        # sem número: o menor corte que dá 15 × 15 mm
# b.aplainar_base(corpo, corte_mm=3)  # ou quanto tirar, a partir do ponto mais baixo
```

É uma booleana com um cubo escondido (`corte_slot1_corpo`), que `validar()` e
`exportar()` ignoram. Numa esfera de 15 mm de raio o corte fica em ~2,3 mm. **Aplaine
por último**, depois de `estilo()` e `espelhar()`: Subdivision ou Remesh depois da
booleana arredondam a base de novo. Peça fina demais para chegar a 15 mm recusa com
`ValueError`: apoie num disco do mesmo slot. O resto da peça não desce: o slicer põe
o ponto mais baixo na mesa.

---

## Primitivas

Todas devolvem o objeto já no contrato (nome e `cor_#rrggbb`), centrado em `centro`,
com a origem no zero do mundo, e fecham sem buraco:

```python
b.esfera("slot1_cabeca", 9, (0, 0, 9), COR)                    # icosfera
b.capsula("slot1_braco", 4, 30, (0, 0, 15), COR)               # raio, altura de ponta a ponta
b.caixa_arredondada("slot1_base", (40, 30, 6), (0, 0, 3), COR, raio=2)
b.cone_arredondado("slot1_vaso", 20, 14, 30, (0, 0, 15), COR, raio_borda=2)
b.toro("slot2_boia", 20, 5, (0, 0, 5), COR)                    # raio maior, raio do tubo
```

- `caixa_arredondada` é um cubo com o modificador *Bevel*; o raio encolhe sozinho até
  metade do menor lado. A base continua plana, menor em `2 × raio`.
- `cone_arredondado` tem base plana e as bordas arredondadas; `raio_topo=0` faz cone
  de ponta (a ponta não arredonda).
- Cápsula, cone e toro são perfis girados em volta de Z (`b.revolucao()`); `segmentos`
  e `aneis` controlam a resolução. Poucos segmentos também dão visual low-poly.
- Cápsula em pé e toro deitado mal encostam na mesa: `aplainar_base`.

---

## Espelhar

Modele só um lado e espelhe pelo plano do zero do mundo:

```python
orelha = b.esfera("slot1_orelha", 5, (12, 0, 28), COR)
b.espelhar(orelha)            # eixo="X" (padrão), "Y" ou "Z"
```

É o modificador *Mirror* com *bisect*: corta o que passa do plano, fica com o lado
onde está a maior parte da malha e solda a emenda. A metade pode atravessar o plano
(vira uma peça só, fechada) ou ficar longe dele (vira duas, no mesmo objeto). Evite
face deitada exatamente sobre o plano.

---

## Estilos prontos

```python
b.estilo(corpo, "low-poly")   # ou "liso", "facetado"
```

| Estilo | Modificadores | Quando |
|---|---|---|
| `low-poly` | *Decimate* planar (15°) | bicho geométrico, facetas grandes |
| `liso` (chibi) | *Subdivision* 2 + *Remesh* voxel | boneco arredondado; funde as cascas sobrepostas do objeto numa malha só |
| `facetado` | *Decimate* por colapso (15% das faces) | pedra, cristal, triângulos irregulares |

Os modificadores entram no fim da pilha e `validar()` mede a malha com eles aplicados.
No `liso` o voxel cresce com a peça (0,25 mm até 50 mm, depois maior / 200): detalhe
menor que o voxel some. Low-poly e facetado precisam de malha com faces para tirar:
use `sub=4` na esfera. Depois do estilo, `aplainar_base`.

---

## Litofania a partir de imagem

Placa fina que mostra a foto contra a luz: escuro fica grosso, claro fica fino. Só
com imagem **do próprio usuário** ou licenciada; personagem ou marca na foto é o caso A
de `limites.md`. Pergunte de onde vem a imagem antes de modelar.

```python
FOTO = r"<caminho da imagem do usuário>"
LARGURA = 100.0      # mm, só a imagem; a moldura soma dos dois lados

b.preparar_cena()
placa, medidas = b.litofania(FOTO, largura_mm=LARGURA)
# luminária: b.litofania(FOTO, largura_mm=LARGURA, cilindro=True)
b.imprimir_json(medidas)
```

`litofania()` monta o sólido fechado `slot1_litofania` na espessura máxima, subdividido,
e põe um modificador *Displace* com a imagem que afunda só a face da imagem: preto fica
em `maximo` (3 mm), branco em `minimo` (0,8 mm; abaixo de 0,6 mm recusa). A moldura
(`moldura_mm`, 3 mm, mínimo 1 mm) fica na espessura máxima. A cor padrão é branco: é
nele que a litofania funciona.

A malha não fica mais fina que o pixel da imagem nem que `mm_por_pixel` (0,2 mm), e
engrossa sozinha acima de 800 mil vértices. `medidas` diz o passo, os vértices e o
`total_mm`. A imagem se lê do lado do relevo: na placa, por cima; no cilindro, por
fora. No cilindro a largura com a moldura vira a volta inteira, e a emenda é uma faixa
da moldura. A placa deitada imprime sem suporte; o cilindro, em pé.

Depois é igual: `validar()`, salvar e mostrar. Ajuste é mudar os números e rodar de novo.

---

## Validar (passo 1c)

```python
resultado = b.validar()
b.imprimir_json(resultado)
```

Precisa dar `ok: true`. `validar()` confere contrato, material, malha fechada, volume,
limite da máquina, cor única por slot e sobreposição entre cores, sempre na malha com
modificadores aplicados. Base pequena (ou peça que toca a mesa num ponto) e peça que
pode tombar entram em `avisos`, com a medida em `base` (`area_mm2`, `lados_mm`): não
reprovam, mas leve ao resumo ou aplaine (veja [Base plana](#base-plana)). Objeto acima
da mesa precisa estar **apoiado**: `apoio` traz, por objeto, quanto % do fundo está sobre
outro (uma cópia descida 0,12 mm cruzada com os de baixo). Abaixo de 95% é aviso
`N% do fundo sem apoio`, abaixo de 50% é erro: olho encostado num ponto, relevo que
passou da borda. Limite e slots vêm da máquina configurada
(`config.py maquina <nome>`), e `b.exportar()` usa os mesmos. Passar
`b.validar(max_slots=4, limite_mm=175)` continua valendo e vence o config. Se o config
estiver ilegível, ela usa os limites da A1 e diz o motivo em `avisos` (não reprova). A
lista `erros` diz o que corrigir. A linha sai no console com o prefixo `RESULTADO`.

Altura em múltiplo de camada não é cobrada aqui: em forma curva não existe. Avise na
mensagem se houver detalhe fino, porque traço abaixo de 0,8 mm não sai.

---

## Salvar e exportar

Passo 1: salve a cena, para o usuário abrir. Passo 3, só com o OK:

```python
b.salvar(r"<pasta_saida>/<nome-da-peca>.blend")   # passo 1
relatorio = b.exportar(r"<pasta_saida>/<nome-da-peca>.3mf")   # passo 3
b.imprimir_json(relatorio)
```

`exportar()` valida de novo e recusa cena com erro. Daí em diante é igual ao Fusion:
`scripts/fatiar.py` no passo 4.
