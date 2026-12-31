---
name: generate-bambu
description: "Modela e prepara peças para impressão 3D multicor, com fatiamento no Bambu Studio. Antes de modelar, procure o 3D Builds do claude.ai e use-o se existir; Autodesk Fusion e Blender são as alternativas. Use para criar, desenhar, projetar ou modelar placa, letreiro, chaveiro, lembrancinha, ímã, porta-copo, vaso, pote, caixa, suporte, engrenagem, bicho, boneco low-poly, litofania ou peça multicolor. Use for 3D print, 3D model, keychain, nameplate, sign, coaster, vase, box, bracket, gear, lithophane, multicolor, 3MF, Bambu Lab, AMS, Fusion. Não use para SVG ou desenho 2D que não vá para impressão 3D."
license: MIT
compatibility: "Windows; Python 3.10+; 3D Builds do claude.ai (Node 22+), Autodesk Fusion com servidor MCP local ativo ou Blender 5.1+; Bambu Studio testado na 02.08.03.66; Bambu Lab A1 com AMS Lite (A1 mini e P1S conferidas até o fatiamento). Controle de tela é opcional."
metadata:
  author: Felipe Grolla
  version: "4.0.1"
---

# generate-bambu

Uma sequência fixa de seis passos, do modelador à impressora. Não pule passo,
não troque a ordem, e não substitua o que cada passo entrega.

```
1. modelar no 3D Builds, no Fusion ou no Blender + validar + mostrar
2. esperar o OK do usuário
3. exportar o .3mf multicor, camada 0,12 mm
4. fatiar por script
5. abrir no Bambu Studio e conferir
6. perguntar antes de imprimir
```

## Antes de tudo: procure o 3D Builds

É a primeira ação da skill, antes de ler arquivo, rodar script ou escrever geometria:

1. Procure nas suas ferramentas as de artifact por tipo (`list_types`, `create_from_type`).
   Ferramenta adiada ou carregada sob demanda também conta: busque e carregue antes de
   concluir que não tem.
2. Se achar, liste os tipos procurando `3D`. Havendo **3D Builds**, o passo 0 roda com
   `--builds-3d`.
3. Diga o resultado em uma linha: "3D Builds disponível: vou modelar nele" ou "3D Builds
   não está disponível aqui: vou ver Fusion e Blender".

É a capacidade que conta, não o nome do agente. Sem terminal para rodar o passo 0, o 3D
Builds continua sendo a primeira escolha. Nunca conclua que ele não existe sem ter
procurado.

**Seis regras que valem o fluxo inteiro:**

- **Um modelador por peça, escolhido no passo 0.** Toda geometria nasce por
  script: nos arquivos Partdown do 3D Builds, no Fusion via `fusion_mcp_execute`, ou no
  Blender. Medida exata é 3D Builds ou Fusion. Nunca gere SVG, OpenSCAD, CadQuery ou malha
  solta em Python como substituto (a Partdown é o CAD do 3D Builds, não um substituto), e
  não troque de modelador em silêncio se o escolhido não responder ou falhar no meio:
  diga o que falhou e pergunte.
  Importar o SVG ou DXF que o **usuário entregou** (logo dele ou licenciado) não é
  gerar: o arquivo vira sketch no modelador e a peça nasce lá, por script (passo 0,
  item 1). Você nunca escreve, desenha nem redesenha o SVG.
- **A saída é `.3mf`, e só.** Nunca ZIP, nunca STL, nunca OBJ. São dois
  arquivos: o `.3mf` da peça, com um objeto por slot do AMS, e o fatiado que
  sai dele em `_fatiados/`.
- **A prévia é a peça aberta no modelador.** O usuário gira a peça lá, na tela
  dele; no 3D Builds, no link do artifact. Seus screenshots e imagens servem para **você**
  conferir o que construiu antes de mostrar — não são a prévia, e nunca substituem o
  arquivo aberto.
- **Nada de "de memória".** Se for falar do que está na tela do modelador ou do
  Bambu Studio, capture a tela e leia. Se não conseguir, diga isso e peça o
  dado ao usuário. Nunca presuma.
- **O `.3mf` só nasce depois do OK.** O passo 1 modela e salva o design, mas
  não exporta arquivo de impressão nenhum.
- **Você nunca imprime.** Nenhum script desta skill envia peça para a
  impressora. Quem clica em *Print plate* é o usuário, sempre. Controle de tela
  não clica nesse botão nem em *Send*, nem depois de um "sim".

Arquivos desta skill (leia sob demanda):

| Arquivo | Quando |
|---|---|
| `referencias/3dbuilds.md` | peça no 3D Builds — contrato de cores, exemplo, conferência e exportação |
| `referencias/fusion-api.md` | peça no Fusion — receitas testadas de script, validação, cor, exportação |
| `modelos/` | peça no Fusion que casa com chaveiro, porta-copo, placa com texto, vaso, caixa com tampa, engrenagem, suporte de celular, tag de mala, organizador de gaveta, porta-cartão, plaquinha de mesa ou logo do próprio usuário (SVG/DXF) em relevo — ponto de partida (o README diz quais ainda não rodaram no Fusion) |
| `helpers/fusion_kit.py` | peça no Fusion — funções comuns dos modelos (cor, texto, arestas) e a câmera do 1d (zoom, corte); o modelo importa |
| `referencias/blender-api.md` | peça no Blender — receitas testadas |
| `helpers/blender_3mf.py` | peça no Blender — importe no script |
| `scripts/detectar_modeladores.py` | passo 0 — qual modelador usar |
| `scripts/validar.py` | passo 1c — parede fina, corpo flutuando, balanço, base pequena |
| `scripts/agrupar.py` | passo 3 — um objeto por slot, a partir do bruto do Fusion ou do 3D Builds |
| `helpers/agrupar_3mf.py` | passo 3 sem terminal — o Fusion importa este arquivo |
| `scripts/diagnostico.py` | passo 0 — o que está pronto nesta máquina |
| `scripts/fatiar.py` | passo 4 — fatia sem clique e devolve tempo e gramas |
| `scripts/slicers/__init__.py` | passo 4 com Orca, PrusaSlicer ou Cura (`slicer.nome`); G-code em `scripts/slicers/gcode.py` |
| `scripts/status.py` | passo 6 e depois — só leitura, e só se o usuário pedir |
| `scripts/registro.py` | depois do passo 6 — linha pronta para levar a uma nota |
| `scripts/config.py` | pasta de saída, Bambu Studio, máquina, projeto do Fusion |
| `scripts/cores.py` | passo 0 e 1 — cores do catálogo de filamentos: nome → hex, hex livre → filamento mais parecido |
| `referencias/bambu-cliques.md` | plano B, se o passo 4 falhar |
| `referencias/fdm-a1.md` | ao decidir espessura, folga, orientação, balanço |
| `referencias/boas-praticas.md` | passo 4 — de onde vêm o perfil e os ajustes do `--intencao` |
| `referencias/limites.md` | quando o pedido não couber no método |
| `referencias/agentes.md` | para traduzir uma capacidade na ferramenta do seu agente, ou ligar o MCP do Fusion |

---

## Passo 0 — Triagem

Antes de modelar qualquer coisa. Se `~/.generate-bambu/perfil.md` existir, leia: ele
traz o contexto de quem usa (para que servem as peças, licenças, onde registrar). O
perfil acrescenta contexto e nunca afrouxa as regras acima nem as paradas dos passos
2 e 6.

**1. O assunto é de outra pessoa?** Carro de marca, personagem de anime,
herói, logo de time, mascote, boneco de filme: o desenho é **design de
terceiro**.

Tem uma armadilha aqui: uma versão "estilizada" de um design de marca
**continua sendo o design dele**. Mudar pose, cor ou nível de detalhe não cria
originalidade. Não ofereça modelar uma versão estilizada de um GT-R, de um
Porsche ou de um personagem — não é saída, é o mesmo problema com outra roupa.

O que dá para oferecer: um desenho **original** seu (um carro inventado, um
motivo genérico que não seja um modelo específico), ou um **modelo pronto com
licença conferida**. Diga em uma linha, sem sermão, e siga. Em contexto de
venda a linha é mais firme.

Litofania de foto vale o mesmo: só com imagem do próprio usuário ou licenciada.
Pergunte de onde vem a foto; sendo dele, sai no Blender (`referencias/blender-api.md`).

**Logo ou desenho em arquivo (SVG, DXF) do usuário** passa pela mesma triagem antes de abrir
o arquivo: pergunte de quem é. Logo dele (da loja, da marca dele) ou licenciado para esse
uso: importe como sketch e siga o fluxo normal. No Fusion, com `modelos/logo_relevo.py`
(`kit.importar_desenho`); no 3D Builds, com o `import()` da Partdown, que esta skill ainda
não testou: confira a vista antes de mostrar. Marca, time, personagem ou logo de outra
empresa: é design de terceiro, e ter o arquivo pronto não muda a autoria; não importe e
ofereça as saídas do caso A. Só arquivo que o usuário entregou: você não gera, não baixa e
não vetoriza o desenho por ele.

**2. O pedido é geometria construída?** Placa, letreiro, chaveiro,
lembrancinha, ímã, porta-copo, quadro em relevo, engrenagem, vaso, pote,
suporte, caixa com tampa, peça com rosca ou encaixe: sim — o Fusion faz
booleana, fillet, chamfer, shell, rosca e texto. Bicho, boneco e forma orgânica
de ninguém: versão estilizada ou low-poly no Blender. Realismo, não — diga na
primeira resposta e ofereça a versão estilizada: se o usuário topar, **modele e
mostre**.

**3. Quantas cores?** O limite é `maquina.slots`: 4 no AMS e no AMS Lite. Uma cor
= um `slotN` = um objeto no 3MF = um filamento. Acima de 2 cores, avise do custo de
purga.

**Cada cor é um filamento do catálogo**, nunca um hex inventado: a prévia do passo 2
precisa mostrar a cor que vai sair. `python scripts/cores.py listar` dá os filamentos
(`~/.generate-bambu/cores.json`; com `origem: "padrao"` é o PLA Basic da loja, não os
carretéis do usuário — diga isso). Escolha pelo nome com `cores.py nome "Jade White"`
e use o `cor` que ele devolve em `cor_#rrggbb` e nos `COR_*` do modelo. Cor pedida
em hex (ou já no modelo) passa por `cores.py snap "#e8b647"`: se vier `aviso`, use o
filamento sugerido e passe o aviso adiante, com o nome e o ΔE.

**4. Cabe na mesa?** O limite é `maquina.limite_mm` nos três eixos: 250 mm na A1 e na
P1S, 175 mm na A1 mini. Peça maior: diga na primeira resposta e proponha dividir ou
reduzir.

**5. Qual modelador?** Com o 3D Builds achado em "Antes de tudo", passe `--builds-3d`.
Se ainda não procurou, procure agora; só rode sem a flag depois de procurar e não achar.

Rode `python scripts/detectar_modeladores.py --tipo
preciso|organico|qualquer|litofania [--builds-3d]`. Preciso é medida exata, rosca, encaixe
ou texto; orgânico é o estilizado do item 2; qualquer é o que serve em todos; litofania é
a de foto, sempre no Blender. Siga
`escolha.modelador` e diga em uma linha qual foi e por quê. Se `perguntar` vier
`true`, pergunte uma vez e grave em `modelador.preferido`. Sem modelador e sem
pergunta, passe o `motivo` e pare.

**6. O modelador responde?** No 3D Builds, precisa de Node 22+ e de criar o artifact e
baixar o kernel como o guia do tipo manda (`referencias/3dbuilds.md`); se algum falhar, diga
o quê e pergunte se pode usar outro modelador. No Fusion, rode `python
scripts/diagnostico.py`. Se `fusion.estado` for `respondendo`, siga. Nos outros casos, passe
a `instrucao` que ele devolve. Não siga sem ele. No Blender, veja
`referencias/blender-api.md`: com MCP, `get_objects_summary` prova a conexão; sem MCP, o
script roda por terminal.

Sem terminal, teste o Fusion com `fusion_mcp_read`, `{queryType: "document", operation:
"open"}`. Se der erro, peça para o usuário abrir o Fusion e ligar Preferences →
General → API → Fusion MCP Server, com *Apply* e depois *OK*.

**7. Para onde vai o arquivo?** Se `pasta_saida.caminho` vier vazio, pergunte
qual pasta usar e grave com `python scripts/config.py definir pasta_saida
"<pasta>"`.

**8. Qual impressora?** O `diagnostico.py` mostra `maquina`. Para trocar, `python
scripts/config.py maquina "A1 mini"` (ou `A1`, `A1 sem AMS`, `P1S`, `P1P`, `X1C`,
`P2S`). Sem AMS (carretel externo) é `A1 sem AMS`: um slot, uma cor. Se
`impressao_testada` vier `false`, diga em uma linha que esse modelo nunca imprimiu pela
skill (A1 mini e P1S foram até o fatiamento; P1P, X1C e P2S só têm os perfis conferidos).

**9. Qual fatiador?** O padrão é o Bambu Studio, e todo este fluxo foi feito para ele.
Se o usuário usar outro, grave `slicer.nome` (`orca`, `prusa` ou `cura`) e, se o
`diagnostico.py` não achar em `outros_slicers`, o caminho em `slicer.exe`. O Orca segue
o mesmo projeto e os mesmos perfis BBL. Prusa e Cura saem em G-code: precisam de
`slicer.perfis` (os `.ini` exportados do PrusaSlicer) ou `slicer.definicao` (o
`.def.json` da impressora no Cura), e recusam peça multicor em impressora Bambu (não
comandam o AMS).

`referencias/limites.md` tem a triagem completa.

---

## Passo 1 — Modelar, validar e mostrar

O passo mais longo, e o único que o usuário vê antes de decidir. **No Blender,
siga `referencias/blender-api.md` em vez de 1a a 1d:** script com parâmetros no
topo, mesmo contrato de corpos, `validar()` e o `.blend` salvo na pasta de saída
para o usuário abrir. Depois, 1e vale igual.

**No 3D Builds, siga `referencias/3dbuilds.md` (e o que ela dispensa do guia) em vez de 1a a
1d:** uma `.part` por cor, alturas em `N * camada`, medidas principais como `param`,
construir, olhar as vistas (os mesmos itens do 1d, com corte em peça oca), rodar
`no_collisions` e `min_wall` e salvar no artifact. Chaveiro, placa com texto e porta-copo
têm versão em `modelos/3dbuilds/`; nos outros, parta do exemplo da referência. A
imprimibilidade do 1c roda no 3MF exportado para um arquivo temporário, com o `agrupar.py` e
o `validar.py`: esse arquivo serve só para validar, apague depois. No 1e, dê o link do
artifact.

O resto deste passo é do Fusion: leia `referencias/fusion-api.md` antes do 1º script.

**1a. Documento novo.** Um documento por peça: design **paramétrico**,
unidade de exibição **mm**. Crie os *User Parameters* antes da geometria:
`camada = 0.12 mm` e todas as alturas como múltiplos dela (`base = 17 *
camada`, `relevo = 7 * camada`), mais `folga` quando houver encaixe.

**Sobre a camada de 0,12 mm.** O padrão desta skill. Toda altura que o usuário
pedir vira o múltiplo de 0,12 mais próximo — 0,8 mm vira `7 * camada` = 0,84
mm, porque o slicer não sabe fazer 0,8. Diga cada ajuste na mensagem: o
usuário aprova a peça que vai sair, não a que foi pedida.

**1b. Modelar por script.** `fusion_mcp_execute` com `featureType: "script"`;
o código precisa definir `run(context)`, e a API trabalha em **centímetro**.
Prefira scripts curtos, um por etapa (base, relevo, texto, acabamento), para
que um `undo` desfaça só a última.

**Se a peça casa com um modelo de `modelos/`**, parta dele: copie o arquivo, mude só
o bloco de parâmetros do topo e rode inteiro, num script só. Ele já cria o documento
(1a) e segue o contrato abaixo. O que o modelo não cobre entra como script seguinte.

Contrato de corpos — é dele que o resto do fluxo depende:

- **Cada cor é um corpo separado** (`NewBodyFeatureOperation`). Nunca `Join`
  entre cores.
- **Nome `slotN_descricao`** (`slot1_base`, `slot2_detalhe`, `slot3_texto_4`).
  O N é o slot do AMS; todos os corpos do mesmo slot têm a mesma cor.
- **Appearance `cor_#rrggbb`** em todo corpo (receita em `fusion-api.md`), com o
  hex de um filamento do catálogo (passo 0, item 3). É ela que leva a cor para o 3MF.
- Texto vira um corpo por letra e não dá para unir: nomeie todas com o mesmo
  `slotN_` — o passo 3 junta.
- Termine o último script com `app.activeViewport.fit()`.

**1c. Validar.** Rode o script de validação de `fusion-api.md` com
`readOnly: true`. Precisa dar `ok: true`. Ele cobra: todo corpo sólido e com
prefixo `slotN_`; alturas em múltiplos de camada; peça inteira dentro do limite da
máquina; slots dentro de `maquina.slots`, com uma cor por slot; **nenhuma
interferência** entre corpos;
nenhuma cor padrão do Fusion; todo corpo acima da mesa **apoiado** em outro (`apoio`,
% do fundo por corpo: abaixo de 95% aviso, abaixo de 50% erro — letra que passou da
borda, relevo deslocado); base que adere à mesa com pelo menos 15 mm de lado (`base`,
aviso). Qualquer item em `erros` é defeito de geometria, não
opinião — conserte antes de mostrar. Ele também conta as **bandas de cor**:
`camadas_multicor` (camadas com mais de uma cor) e `trocas_estimadas`, com
`sugestoes` de rearranjo. Troca por altura é barata, por região é cara
(`fdm-a1.md`): se a sugestão couber no pedido (subir o relevo para o topo da base,
juntar slots da mesma cor), aplique antes de mostrar; se mudar o desenho, ofereça no 1e.

Depois, a **imprimibilidade**: exporte um 3MF temporário (mesma receita do passo 3,
para `<pasta_saida>/_validar.3mf`) e rode

```
python scripts/validar.py "<pasta_saida>/_validar.3mf"
```

Ele acusa parede ou traço fino (< 0,8 mm aviso, < 0,4 mm erro), ilha pequena,
corpo flutuando ou com o fundo sem apoio, balanço acima de 45°, base pequena ou
peça que pode tombar, relevo menor que duas camadas e slot menor que a purga.
Item com `nivel: "erro"`: conserte antes de mostrar. Os avisos entram no texto do
1e, com a sua sugestão (engrossar, brim, juntar slot). Apague o temporário depois.
Os limites vêm de `fdm-a1.md`.

**1d. Conferir com os olhos e salvar.** Screenshots `iso-top-right`, `front`
e `top` com `fusion_mcp_read` (`queryType: "screenshot"`), mais a **vista do
fundo** (`back` com Y para cima), sempre: todo modelo tem chanfro de base. Depois,
de perto (receitas em `fusion-api.md`, seção Screenshot): **zoom no detalhe**,
no texto ou no menor detalhe, e, em peça oca (caixa, vaso, organizador), a **vista
em corte**, apagada logo depois. Olhe de verdade, item por item:

- margens iguais dos dois lados, e do texto até a borda;
- texto centrado no olho, legível, sem letra cortada ou encostada;
- bordas tratadas: chanfro embaixo, sem aresta viva onde a mão pega;
- nada fora da base nem pendurado; relevo em cima da base, furo onde deveria;
- parede, piso e aba com espessura de verdade (no corte);
- proporção: letra, furo e borda nem espremidos nem perdidos na peça.

Se algo destoar do pedido, conserte e tire de novo. Se o seu agente
não enxergar a imagem que o MCP devolve, diga isso e peça para o usuário
conferir esses pontos no Fusion. Então salve o documento no projeto de
`fusion.projeto`, com o nome da peça em duas a quatro palavras — nunca "Peça" ou
"Teste" (o código cria o projeto se faltar).

**1e. Escreva o texto curto:** diga que a peça está aberta no Fusion para ele
girar e inspecionar; o que é em uma frase; **dimensões finais em mm** nos três
eixos; cada slot com o nome do filamento (`PLA Jade White`), altura e número de
camadas; os ajustes de camada que houve; quantas camadas têm mais de uma cor e as
trocas estimadas (com zero, diga que a cor só troca por altura); e os avisos que
importam, incluindo os de imprimibilidade e as sugestões de rearranjo do 1c.

---

## Passo 2 — Esperar o OK

**Pare aqui.** Pergunte diretamente se está aprovado ou o que mudar.

Na mesma mensagem, pergunte **quantas cópias** vão na placa (padrão 1) e, se o uso
não estiver claro, se a peça é de **enfeite com detalhe**, se tem **pressa** ou se vai
**fazer força** (vira `--intencao detalhe`, `rapido` ou `resistente`; sem resposta,
`padrao`). Lembrancinha
e chaveiro costumam sair em lote: não suponha a quantidade, ela vira `--copias` no
passo 4.

"Ficou bom", "pode ir", "aprovado" contam. Silêncio não conta. A validação ter
passado também não conta — ela diz que a geometria é válida, não que a peça
ficou boa. Quem aprova a forma é quem vai usar ou vender a peça.

**Se pedir ajuste no Blender:** mude os parâmetros no topo do script e rode de
novo, do começo. No Fusion, mude os *User Parameters* (`expression`) quando o ajuste
for de medida, ou rode um script de correção; `fusion_mcp_update → undo`
desfaz o último script. Sempre no **mesmo documento**: valide de novo (1c),
confira (1d) e salve como nova versão (`save`), para o histórico ficar numa
peça só. Quantas voltas forem necessárias.

**No 3D Builds,** o usuário também edita e comenta na página. Antes de ajustar, e de novo
antes do passo 3, leia o artifact: se ele mudou depois do OK, mostre o que mudou e peça o
OK outra vez.

**Se o usuário mandar pular a revisão:** pule, é a peça dele. Mas valide e
diga as dimensões numa linha — custa segundos.

---

## Passo 3 — Exportar o .3mf

Só agora, e só com o OK na mão.

**No 3D Builds:** `cad <root>/project --3mf <pasta_saida>/.<nome-da-peca>.bruto.3mf`, e
o `agrupar.py` abaixo com `--cores "<linha de filamentos que o comando imprimiu>"`
(`referencias/3dbuilds.md`). Mais cores que slots: uma exportação por placa.

**No Blender:** `b.exportar(...)`, de `referencias/blender-api.md`. **No Fusion:**
um script exporta o componente raiz em 3MF com `MeshRefinementHigh` para
`<pasta_saida>/.<nome-da-peca>.bruto.3mf` e imprime o caminho. Depois:

```
python scripts/agrupar.py "<bruto>" "<pasta_saida>/<nome-da-peca>.3mf" --apagar-bruto
```

Sem terminal, o script do Fusion importa `helpers/agrupar_3mf.py` pela pasta da
skill. Colar o helper inteiro é o último recurso. Receitas em `fusion-api.md`.

Do mesmo design que ele aprovou, sem remodelar nada — remodelar abriria
espaço para o arquivo divergir do que foi aprovado.

**Confira o relatório:** um objeto por slot, `tudo_fechado: true`, cor certa
em cada slot, `avisos` vazio, nenhum item de `imprimibilidade` com nível `erro`
(os avisos já foram mostrados no 1e), e o volume de cada slot batendo com a soma dos
volumes dos corpos na validação (diferença acima de 1 % é sinal de corpo
perdido). Se o agrupamento recusar (corpo sem `slotN_`, slot fora do limite, duas
cores num slot, unidade errada), corrija no modelador e exporte de novo.

Um arquivo. Nada de ZIP, nada de pasta com várias peças soltas, nada de STL.

---

## Passo 4 — Fatiar por script

```
python scripts/fatiar.py "<pasta_saida>/<nome-da-peca>.3mf" --abrir --modelador fusion --documento "<nome no modelador>"
```

`--modelador` é o que foi usado: `3dbuilds`, `fusion` ou `blender`.

Boas práticas: `--intencao` com a resposta do passo 2. A geometria liga sozinha brim
(base pequena), aceleração menor (peça esbelta) e suporte (balanço acima de 60°); o
relatório traz `ajustes` com o perfil, as chaves e o motivo de cada uma: diga isso em
uma linha. `rapido` usa 0,24 mm e avisa se o relevo não for múltiplo dela.
`--sem-ajustes` só se o usuário pedir o perfil puro. Detalhes em
`referencias/boas-praticas.md`.

Lote: acrescente `--copias N` com a quantidade do passo 2. O script monta uma grade na
mesma placa (5 mm entre cópias, longe da torre de purga). Se não couberem todas, ele
sai com código 2 e diz `cabem` e quantas `placas` seriam: pergunte ao usuário se
fatia as que cabem (`--maximo`) ou se reduz a quantidade.
Material diferente de PLA em algum slot (PETG, PLA Matte, PLA Silk, TPU): acrescente
`--materiais slot1=PLA,slot2=PETG`. Sem isso, todo slot usa `filamento_padrao`. O
relatório traz `perfis_filamento` e avisa mistura ruim (PLA com PETG não gruda, TPU
no AMS, mesas muito diferentes): repasse o aviso e deixe o usuário decidir.

Sem clique e sem diálogo. O script monta um projeto nativo do Bambu Studio com
os perfis da configuração (0,12 mm, e primeira camada de 0,24 mm para as alturas
seguirem múltiplos da camada), fatia, grava em
`<pasta_saida>/_fatiados/<nome-da-peca>/<nome-da-peca>.gcode.3mf` e anota a peça no
registro local. Ele não fala com a impressora.

O JSON traz `tempo_s`, `peso_g`, `camadas`, `camada_mm`, `dimensoes_mm`,
`filamentos`, `avisos` e `miniatura`; no lote, também `copias` e `por_unidade` (tempo, peso e
gramas por cópia). Compare `dimensoes_mm` com o que o modelador mostrou. Se o
script achar divergência de camada, de filamentos ou de dimensões, ele sai com
erro, e o erro é real: corrija a causa.

Peça multicor deixa lugar para a torre de purga no canto da mesa. Se ela ocupar
quase a mesa inteira nos dois lados, o script recusa e diz até quanto reduzir:
proponha reduzir um lado ou usar uma cor.

| Código | Quer dizer | O que fazer |
|---|---|---|
| 2 | entrada inválida, ou peça não cabe | corrija e exporte de novo |
| 3 | Bambu Studio recusou | leia `erro`; se não resolver, siga o plano B |
| 4 | Bambu Studio não encontrado | peça o caminho e grave em `bambu_studio.exe` |

**Plano B:** `referencias/bambu-cliques.md`, se o script falhar ou não houver
Python. Nunca invente tempo ou gramas.

---

## Passo 5 — Abrir e conferir

O `--abrir` mostra o fatiado no Bambu Studio. Ele abre direto na pré-visualização,
sem diálogo, com a peça colorida, o perfil de 0,12 mm e o botão *Print plate*.

Diga para o usuário conferir ali as cores, o relevo em cima da base e os rolos
carregados. Não afirme o que está na tela sem ver: sem captura de tela, pergunte.

**Sobre os rolos.** Cada `slotN` deveria estar na bandeja N do AMS, mas quem casa
filamento com bandeja é a janela de envio do Bambu Studio. Se o usuário quiser,
`python scripts/status.py --conferir <fatiado>` compara os slots com o que a A1
informa (cor por ΔE2000). Use só com pedido dele: é leitura, mas fala com a impressora.

**Mapear no AMS antes de fatiar** (também só com pedido dele):
`python scripts/status.py --salvar` grava a foto das bandejas em `ams.json`, e
`fatiar.py ... --ams` põe cada slot no filamento da bandeja de cor e material mais
parecidos. O relatório traz `ams.bandeja` (slot → bandeja), `ams.delta_e` e
`ams.faltando`: carretel que não está no AMS, com a bandeja onde colocar (e o nome,
se o usuário tiver `~/.generate-bambu/cores.json`). Diga isso antes do passo 6.

---

## Passo 6 — Perguntar antes de imprimir

Mostre **tempo estimado**, **gramas por filamento** e confirme a camada de 0,12 mm.

Então diga que está pronto e que imprimir é com ele: **clicar em *Print plate* no
Bambu Studio**.

**Pare aqui.** Não há comando nesta skill que envie a peça, e controle de tela não
clica em *Print plate* nem em *Send*. Nunca diga que a peça foi enviada. A peça
vira plástico e tempo de máquina a partir desse clique.

**Depois que ele imprimir**, se pedir para acompanhar:
`python scripts/status.py --acompanhar --notificar` fica ouvindo (só leitura) e imprime
um JSON por evento: `fase`, `progresso` (a cada 5 %, `--a-cada N` muda), `pausa`,
`erro` e `fim`/`falha`. Com `--notificar`, fim, falha, pausa e erro viram toast no
Windows e, se `notificacao.telegram_chat_id` estiver configurado e o token em
`GENERATE_BAMBU_TELEGRAM_TOKEN`, mensagem no Telegram. Ctrl+C encerra.

---

## Depois: registrar

O `fatiar.py` já anotou a peça em `~/.generate-bambu/registro.jsonl`. A
`miniatura` do relatório (PNG vista de cima, ao lado do fatiado) é a mesma prévia que
o Bambu Studio e o Bambu Handy mostram: use-a na nota do registro, se houver. O relatório
traz `registro.id`. Refatiar o mesmo arquivo mantém o mesmo id; outra peça com o mesmo
nome em outra pasta ganha id novo. Para forçar um id, passe `--id A07`. Quem fatiou à mão pelo plano B anota com
`python scripts/registro.py adicionar <fatiado>`.

Para levar a peça a uma nota, rode `python scripts/registro.py linha`, que devolve a
linha Markdown, `nota` e `secao`. Com `nota` preenchida e acesso a notas, insira só essa
linha na seção, sem reescrever a nota. Sem `nota`, ou sem acesso, entregue a linha pronta
para o usuário colar. O perfil pode dizer mais sobre esse destino.

Tempo e gramas só vêm do fatiado. Nunca digite esses números.

**Licença do modelador.** Se a peça for para **venda** e o Fusion estiver numa licença
não comercial, lembre em uma linha que a licença precisa ser revista antes. O Blender
não tem essa trava.

---

## Operações comuns no Fusion

| Peça | Como no Fusion |
|---|---|
| Placa, letreiro, chaveiro, ímã, porta-copo | sketch + extrusão; relevo de cor como corpo novo num plano deslocado |
| Quadro/brasão em camadas | uma extrusão por cor, cada uma num plano `N * camada` acima: uma troca por faixa |
| Texto | `sketchTexts` + extrusão; uma letra por corpo, mesmo `slotN_` |
| Logo do usuário (SVG/DXF dele, autoria triada) | `kit.importar_desenho` (sketch por cor ou camada) + extrusão por cor |
| Vaso, pote, cúpula, anel | `revolveFeatures` com o perfil da parede (no plano XZ, Y do sketch = −Z) |
| Caixa, copo, estojo | extrusão + `shellFeatures` |
| Bordas | `filletFeatures`; chanfro de 0,5–1 mm na base contra empenamento |
| Rosca, encaixe | `threadFeatures`, booleana com `folga` (`fdm-a1.md`) |

Receitas de cada uma em `referencias/fusion-api.md`.

---

## Calibração — uma vez, antes de confiar nas medidas

A placa de calibração está descrita no fim de `fusion-api.md`: modele no Fusion (ou no
modelador em uso, com as mesmas medidas) e siga a sequência normal (~12 g, ~40 min). O
desvio sistemático que sobrar nos furos é a **folga de processo** da máquina: grave no
parâmetro `folga` das peças seguintes.

---

## Se o usuário não estiver acompanhando

O passo 2 é parada obrigatória. Se ele não responder, pare ali: modele,
valide, confira, salve a peça no modelador, deixe tudo pronto com a mensagem de
validação. Não exporte o `.3mf`, não fatie, não abra o Bambu Studio.
