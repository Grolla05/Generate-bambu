# Peças-base

As daqui são do Fusion. As do 3D Builds estão em [`3dbuilds/`](3dbuilds/README.md).

Pontos de partida já rodados no Fusion. Quando o pedido casa com uma destas
peças, parta do arquivo em vez de escrever o script do zero: copie, mude **só o
bloco de parâmetros** do topo e rode o arquivo inteiro com `fusion_mcp_execute`
(`featureType: "script"`), com `HELPERS` apontando para a pasta `helpers/` da
skill (o `carregar_kit()` do modelo importa `helpers/fusion_kit.py` de lá, sempre
com `importlib.reload`). Cada script abre um documento novo, cria os *User
Parameters* com as alturas em `N * camada`, nomeia os corpos `slotN_` com a cor
`cor_#rrggbb`, enquadra a vista e imprime um resumo em JSON. Nenhum exporta nada:
depois dele vêm a validação (1c), a conferência (1d) e o OK do passo 2, como em
qualquer peça.

Conferidas em 21/11/2026 no Fusion 2706.1.17 (Python 3.14): todas deram `ok: true`
na validação de `referencias/fusion-api.md`, com os parâmetros padrão. Refeitas sobre o
`helpers/fusion_kit.py` em 05/12/2026: mesmos volumes por corpo e `ok: true`.

**Ainda não rodada no Fusion:** `porta_cartao.py` (05/12/2026). `engrenagem.py` (com chaveta),
`suporte_celular.py` (com passagem de cabo), `tag_nome.py`, `plaquinha_mesa.py` (reclinada,
duas linhas), `letreiro_pe.py` (`'bolo'` e `'mesa'`), `medalha.py` (ímã embutido e argola) e o
`organizador_gaveta.py` com `EMPILHAVEL` rodaram com `ok: true` em 06/12/2026 (#71).
O `organizador_gaveta.py` rodou com `ok: true` em 06/12/2026, com os cantos internos da #63, e
com o fundo vazado da #73. O `logo_relevo.py` rodou com `ok: true` em 06/12/2026 (#74), em
relevo e embutido, com as fixtures de `tests/fixtures/` (SVG em duas cores, DXF em duas layers). O esqueleto do `porta_cartao.py` passa nos testes, mas falta a
rodada no Fusion com `ok: true` na validação: na primeira vez que usá-lo, rode, valide e confira
as vistas antes de mostrar.

| Arquivo | Peça | Slots | Parâmetros principais | Pegadinha que já resolve |
|---|---|---|---|---|
| `chaveiro.py` | placa com furo e nome em relevo, 60 × 30 mm | 1 placa, 2 nome | `NOME`, `LARGURA`, `ALTURA`, `FURO`, `ESTILO_COR`, `FACE_NA_MESA` | nome encolhe até caber ao lado do furo; para abaixo de 6 mm |
| `chaveiro_contorno.py` | base que segue o contorno do nome (offset 2,5 mm) e argola na ponta | 1 base, 2 nome | `NOME`, `LARGURA_MAX`, `ALTURA_MAX`, `OFFSET`, `ESTILO_COR`, `FACE_NA_MESA` | miolo das letras vira base; canto arredondado antes do offset (sem espinho) e fresta fechada; ponte sob o nome e argola tangente à 1ª letra: base num pedaço só |
| `porta_copo.py` | disco Ø90 com borda em relevo e texto embutido rente | 1 disco, 2 borda + texto | `DIAMETRO`, `TEXTO`, `ESTILO_COR`, `BORDA_CAMADAS`, `TEXTO_CAMADAS`, `FACE_NA_MESA` | copo apoia só no anel, sobre disco liso (texto embutido); em `'relevo'`, borda 3 camadas acima do texto; chanfro antes do relevo; com `FACE_NA_MESA`, borda embutida e copo na face lisa |
| `placa_texto.py` | letreiro 150 × 50 mm com moldura e contorno opcional do texto | 1 placa, 2 moldura, texto e contorno no slot da cor (novo se a cor for outra) | `TEXTO`, `LARGURA`, `ALTURA`, `COR_TEXTO`, `CONTORNO_MM`, `COR_CONTORNO`, `FACE_NA_MESA` | texto que transborda a caixa do `setAsMultiLine`; slot do texto e do contorno segue a cor |
| `vaso.py` | vaso de revolução, 80 mm, com pé recuado, boca arredondada, dreno opcional, perfil reto ou em spline (`RAIOS`), textura (nervuras, canais ou facetado, que pode girar com `TORCAO_GRAUS`) e modo vaso espiral maciço | 1 vaso | `ALTURA_CAMADAS`, `PERFIL`, `RAIO_BASE`, `RAIO_TOPO`, `RAIOS`, `PAREDE`, `PE_CAMADAS`, `PE_RECUO`, `DRENO_MM`, `TEXTURA`, `FACETAS`, `TORCAO_GRAUS`, `MODO_VASO` | Y do sketch é −Z no plano XZ; recusa qualquer trecho do perfil acima de 45°, na spline ponto a ponto (antes na spline natural do kit, depois na curva do Fusion); canto piso/parede em arco encolhe até caber; canal não deixa parede < 0,8 mm; nervuras e canais só no perfil reto; `MODO_VASO` só vale com 1 cor e pede `spiral_mode` no fatiador (o JSON avisa) |
| `caixa_tampa.py` | caixa 80 × 60 × 40 mm e tampa de encaixe, cantos arredondados, trava opcional | 1 caixa e tampa; 2 tampa se `COR_TAMPA` for outra | `COMPRIMENTO`, `LARGURA`, `ALTURA_CAMADAS`, `FOLGA`, `COR_TAMPA`, `RAIO_CANTO`, `RAIO_FUNDO`, `TRAVA`, `DEDEIRA`, `LABIO` | aba da tampa por dentro da parede menos a `folga`, com o raio de dentro menos a `folga` (folga igual no canto) e chanfro de entrada só por fora da ponta; fillet vertical antes do shell e recusa raio até a parede; `TRAVA = 'snap'` (ressalto de 0,3–0,4 mm no meio de cada lado da aba, rebaixo na parede, flancos de 45°) ou `'ima'` (pilares nos cantos e ímã embutido, camadas da pausa no JSON); lábio de 0,5 mm esconde a linha da folga; duas cores lado a lado avisam ~67 camadas com troca |
| `engrenagem.py` | engrenagem reta, módulo 2, 20 dentes, furo com chaveta | 1 engrenagem | `MODULO`, `DENTES`, `FURO`, `CHAVETA`, `ESPESSURA_CAMADAS` | evolvente amostrada ponto a ponto; recusa módulo < 1 mm, furo que come o pé do dente e chaveta a menos de 1,5 mm dele |
| `suporte_celular.py` | suporte de mesa, encosto a 65°, passagem de cabo | 1 suporte | `ANGULO`, `ENCOSTO`, `APOIO`, `LARGURA_CAMADAS`, `CABO` | impresso de lado (sem balanço); recusa encosto que passa da base e tomba; janela do cabo abre a 45° para a frente (o teto dela não fica no ar) |
| `tag_nome.py` | tag de mala 85 × 45 mm com fenda para fita | 1 placa, 2 nome | `NOME`, `LARGURA`, `ALTURA`, `RASGO`, `ESTILO_COR`, `FACE_NA_MESA` | fillet só nos cantos de fora; fenda com pontas em meia-lua (a fita não gasta no canto); nome encolhe até caber ao lado dela |
| `organizador_gaveta.py` | bandeja 150 × 100 × 40 mm em grade, cantos de dentro arredondados, fundo vazado opcional | 1 bandeja | `COLUNAS`, `LINHAS`, `ALTURA_CAMADAS`, `PAREDE_CAMADAS`, `RAIO_CANTO`, `RAIO_FUNDO`, `FUNDO_VAZADO`, `EMPILHAVEL` | uma extrusão por divisória somada à bandeja; fundo, pé e junta das divisórias num fillet só; recusa parede < 0,8 mm; furos hexagonais só no miolo de cada compartimento; `EMPILHAVEL` recua o pé (degrau a 45°) para entrar na boca da de baixo e rebaixa as divisórias |
| `porta_cartao.py` | porta-cartão de visita 100 × 40 mm | 1 base, 2 borda + encosto | `COMPRIMENTO`, `PROFUNDIDADE`, `BORDA_CAMADAS`, `ENCOSTO_CAMADAS` | recusa vão menor que o maço de cartões |
| `plaquinha_mesa.py` | plaquinha 100 × 45 mm reclinada em dois pés de encaixe, nome em duas linhas | 1 placa + pés, 2 texto | `TEXTO`, `LARGURA`, `FOLGA`, `RASGO_CAMADAS`, `ANGULO`, `FACE_NA_MESA` | rasgo do pé = espessura da placa + 2 × folga, inclinado até 45° (sem suporte), tudo deitado na mesma placa; recusa ângulo que tomba o pé; com `FACE_NA_MESA`, só a placa vira |
| `letreiro_pe.py` | topo de bolo ou letreiro em pé: letras unidas por barra, 140 mm | 1 estrutura (+ pés), 2 face | `TEXTO`, `MODO`, `LARGURA`, `ALTURA_TEXTO`, `BARRA`, `PALITO`, `COR_FACE` | impresso deitado (letra nenhuma em balanço); barra pega a linha de base de todas as letras e recusa pedaço solto (pingo, acento); `'bolo'` com palitos pontudos, `'mesa'` com pés de rasgo |
| `medalha.py` | medalha ou ímã de geladeira Ø70 com borda, texto em arco e nome | 1 disco, 2 borda + textos | `TEXTO`, `TEXTO_ARCO`, `DIAMETRO`, `IMA`, `IMA_MODO`, `ARGOLA` | ímã embutido no centro com a camada da pausa no JSON (`pausa_camada`, `mensagem_ima`); texto embutido recusado se comer o teto do ímã; argola opcional para fita |
| `logo_relevo.py` | logo ou desenho do **próprio usuário** (SVG ou DXF) sobre placa arredondada, 60 mm de largura | 1 placa, 2 em diante uma por cor (ou camada) do arquivo | `ARQUIVO`, `LARGURA_MM`, `MARGEM`, `CORES`, `UMA_COR`, `ESTILO_COR`, `CHANFRO_BASE`, `ACABAMENTO_TOPO` | só com autoria triada (logo dele ou licenciado); para com erro se `ARQUIVO` for o marcador ou não existir; escala mantendo a proporção; furo do "o" não vira área; o que o arquivo pinta por cima corta o de baixo (sem interferência); traço < 0,4 mm para com a largura que resolve, < 0,8 mm avisa; mais cores que `SLOTS` para com erro |

## Regras dos modelos

- O que é comum fica em `helpers/fusion_kit.py`: `documento_novo()`, `colorir()`,
  `texto_que_cabe()`, `arestas_verticais()`, `plano_em()`, `perfil_por_area()`,
  `cm()`. Um conserto lá vale para todos; o modelo não redefine essas funções
  (`tests/test_modelos.py` cobra). Último recurso, se o import falhar: colar o
  `fusion_kit.py` inteiro no começo do script e trocar `kit.` por nada.
- Encaixe funcional também vem do kit, numa linha: `kit.bolsao_ima()` (devolve a camada
  da pausa no ímã embutido), `kit.inserto_porca()` (porca M3/M4 ou inserto a quente),
  `kit.furo_escareado()`, `kit.pendurador()` e `kit.pino_alinhamento()`. Vão depois da
  base e antes do `chanfro_base`. Medidas e tabela em `referencias/fusion-api.md`
  (seção *Encaixes prontos*).
- Textura também vem do kit: `kit.nervuras()` e `kit.facetado()` (vaso, `TEXTURA`),
  `kit.grade_hex()` (fundo vazado) e `kit.recartilhado()`
  (tampa, botão), depois do `chanfro_base` e do `acabamento_topo`. Padrão limitado a `kit.INSTANCIAS_MAX` cópias e corte que nunca deixa
  parede abaixo de 0,8 mm (seção *Texturas de superfície* de `referencias/fusion-api.md`).
- Toda peça chanfra a aresta de baixo com `kit.chanfro_base(corpo, CHANFRO_BASE)`
  (0,5 mm por padrão, 0 desliga): a primeira camada sai esmagada e mais larga, e o
  chanfro esconde a rebarba. Vai logo depois da base, do fillet vertical e do shell,
  antes das camadas de cor; em todo corpo que toca a mesa (caixa e tampa, placa e
  pés). A validação 1c avisa aresta de baixo sem chanfro.
- A aresta de **cima** também não fica viva (corta a mão, lasca e marca as camadas):
  `kit.acabamento_topo(corpo, ACABAMENTO_TOPO, ACABAMENTO_MM, margem, espessura)`, com
  `ACABAMENTO_TOPO = 'fillet' | 'chanfro' | 'nenhum'` no bloco de parâmetros (fillet de
  0,5 a 1 mm, chanfro de 0,4 a 0,6 mm). Pega as arestas do plano mais alto do corpo
  (contorno, furo, rasgo, boca da caixa). Vai depois do fillet vertical, do shell e do
  `chanfro_base`, e **antes** de qualquer relevo: o raio precisa ser menor que a margem
  até o relevo (`RECUO`, `MARGEM`), senão o relevo fica pendurado sobre a curva, e o
  kit para com erro. Onde o relevo encosta na beira (borda e encosto do
  `porta_cartao.py`), o acabamento vai no topo do relevo, não na base. A tampa da
  `caixa_tampa.py` não leva: a face vista é a de baixo (chanfro de base) e a ponta da
  aba leva o chanfro de entrada (`CHANFRO_ABA`, só no contorno de fora, com
  `kit.chanfro_arestas()`). O `vaso.py` fica de fora: a boca dele é da #67.
- Peça oca (caixa, organizador) não fica com canto de **dentro** vivo (junta sujeira e
  racha na quina): `kit.fillet_cantos(corpo, RAIO_CANTO)` nas arestas verticais de fora
  **antes** do shell (o shell herda, e o canto de dentro sai com `RAIO_CANTO - parede`)
  e `kit.fillet_interno(corpo, RAIO_FUNDO)` depois do shell e das divisórias, antes do
  `acabamento_topo`: pega toda aresta côncava (fundo × parede, fundo × divisória,
  divisória × parede). `RAIO_CANTO = 0` deixa o canto vivo e `kit.checar_raio_canto()`
  recusa raio até a parede (o de dentro sairia vivo); `kit.checar_raio_fundo()` recusa
  fundo maior que o canto de dentro. Peça que encaixa por dentro (aba da tampa) usa
  `kit.retangulo_arredondado()` com o raio de dentro menos a `folga`.
- Segunda cor **por cima ou rente**: os modelos planos com segunda cor (`chaveiro.py`,
  `chaveiro_contorno.py`, `placa_texto.py`, `porta_copo.py`, `tag_nome.py`,
  `plaquinha_mesa.py`) têm `ESTILO_COR = 'relevo' | 'embutido'` e `EMBUTIDO_CAMADAS`
  (3 a 5, padrão 4 = 0,48 mm). `'embutido'` chama `kit.embutir(base, perfil,
  EMBUTIDO_CAMADAS)` no lugar do `addSimple` do relevo: rebaixo na base com a forma do
  perfil e corpo da outra cor preenchendo, rente ao topo. Superfície lisa, que não junta
  sujeira e não gasta; a peça fica com a altura só da base. Vem **depois** do
  `acabamento_topo`, com a mesma margem até a beira: perfil que passa da parte plana do
  topo (curva do fillet) faz o kit parar com erro. O `porta_copo.py` sai `'embutido'` por
  padrão (o copo apoia no anel, sobre disco liso; a borda continua em relevo); os outros,
  `'relevo'`. Na `placa_texto.py` a moldura também entra embutida. Custo: as
  `EMBUTIDO_CAMADAS` do topo têm as duas cores (troca por região em cada uma), enquanto o
  relevo troca de cor uma vez só, acima da base; a validação 1c mostra as
  `trocas_estimadas` e isso vai na mensagem do 1e. Gravado (rebaixo sem segunda cor) não
  entrou.
- **Face na mesa** (acabamento da placa texturizada): os mesmos seis modelos têm
  `FACE_NA_MESA = False`. Com `True`, a face decorada sai virada para a Textured PEI
  Plate, com o fosco uniforme da placa e a cor nas primeiras camadas, as mais nítidas.
  O modelo é feito como sempre e o kit cuida do resto: `kit.estilo_da_face()` força
  `'embutido'` (em relevo, a base ficaria apoiada só nas letras, impressa no ar; no
  `porta_copo.py` a borda também entra embutida e o copo apoia na face lisa inteira);
  `kit.chanfro_base(..., FACE_NA_MESA, margem)` chanfra as arestas do **topo**, a face
  que vai à mesa, e recusa chanfro maior que a margem até a cor; `kit.acabamento_topo(...,
  FACE_NA_MESA)` vai nas arestas de **baixo**, que viram o topo: um em cada face, sem
  disputar aresta. No fim, `kit.face_na_mesa(root)` gira os corpos 180° em torno de Y e
  sobe `base` (duas features Move, paramétricas): a cor fica de `0` a `EMBUTIDO_CAMADAS ×
  camada` e a base por cima. Girar é espelhar em XY e em YZ: visto de cima o texto sai
  espelhado, e lê certo para quem tira a peça da mesa e a vira. Na `plaquinha_mesa.py`
  só a placa vira; os pés ficam em pé. O JSON traz `face_na_mesa` e `aviso_face`, que
  avisa traço estimado abaixo de 1 mm (`kit.aviso_face_na_mesa()`): linha fina na
  primeira camada descola. A primeira camada multicor pede limpeza de bico entre as
  cores (a A1 faz). Na conferência visual, a vista do fundo (`back`, com Y para cima)
  mostra a face decorada; a placa sai sem `CONTORNO_MM` (só existe em relevo).
- **Desenho do usuário** (SVG ou DXF): `kit.importar_desenho(root, ARQUIVO, plano,
  LARGURA_MM, UMA_COR)` importa como sketch, escala e separa os perfis por cor de
  preenchimento (ou camada do Inkscape, ou layer do DXF); `kit.slots_dos_grupos()` dá o slot
  e o filamento de cada grupo, `kit.extrudar_grupos()` ou `kit.embutir_grupos()` fazem os
  corpos. Só com arquivo que o usuário entregou e cuja autoria passou pela triagem do passo
  0 (logo dele ou licenciado, caso A de `referencias/limites.md`): a skill não gera o SVG.
  O `ARQUIVO` fica como marcador no modelo e o script para com erro se não for trocado.
  Receita em `referencias/fusion-api.md` (seção *Desenho do usuário*).
- Medidas em **mm** no bloco de parâmetros; o script converte para centímetro.
- Altura nunca entra solta: é `*_CAMADAS`, multiplicada por 0,12 mm.
- Uma cor por slot. Mudar a cor de um elemento para outra já usada move o corpo de
  slot só onde o script prevê (`placa_texto.py`, `caixa_tampa.py`); nos outros, mantenha as cores
  diferentes por slot.
- Texto: `kit.texto_que_cabe()` mede a bounding box na **largura e na altura real**
  (acento e descendente contam), limita a letra a `TEXTO_PROP_MAX` (60 %) da altura
  livre e centra pela forma, não pela linha de base. Para com erro abaixo de
  `TEXTO_MIN_MM` (6 mm, o mínimo de `fdm-a1.md` para relevo). O JSON traz
  `bbox_texto_mm` e `folga_texto_mm` (sobra até a borda da área livre), mais
  `traco_texto_mm` (perna da letra estimada pela tabela `TRACO_FONTE` do kit) e
  `aviso_texto` quando o traço fica abaixo de 0,8 mm (Arial a 6 mm tem ~0,54 mm;
  Arial Black, ~0,9). O aviso vai na mensagem do 1e; a medida de verdade, no 3MF, é
  a do `scripts/validar.py`.
- Várias linhas só com `\n` explícito no texto (`'Felipe & Ana\n12.12.2026'`): sem
  ele o texto é sempre uma linha, e o Fusion não quebra sozinho no espaço. As linhas
  saem centradas uma sobre a outra; o conjunto é medido e encolhido nos dois eixos,
  com a letra partindo de 60 % da altura livre dividida pelas linhas, e centrado como
  um bloco. Linha em branco é recusada. Texto sem `\n` sai igual ao de antes.
- Texto em arco (porta-copo, medalha, plaquinha redonda): `kit.texto_em_arco()` põe o
  texto num arco concêntrico, numa faixa entre dois raios (`'cima'` ou `'baixo'`,
  lendo da esquerda para a direita), com 60 % da largura da faixa de letra e no máximo
  `ARCO_MAX` (140°) de arco. No `porta_copo.py`, `TEXTO_ARCO` liga o arco junto da
  borda e o texto do meio encolhe para dentro dele; `''` (padrão) deixa a peça como era.
- Contraste: todo modelo com texto devolve no JSON `contraste_texto` (razão do WCAG
  entre a cor do texto e a cor onde ele apoia, de 1 a 21) e `aviso_contraste` abaixo
  de 3:1 (`kit.CONTRASTE_MIN`), com o filamento do catálogo de maior contraste com o
  apoio (`kit.CORES_CATALOGO`, cópia do padrão de `scripts/cores.py`; o teste cobra) e
  a saída do contorno. Amarelo sobre branco dá ~1,2:1. O aviso vai na mensagem do 1e;
  as cores padrão de todo modelo passam (`tests/test_modelos.py` cobra).
- Contorno (outline): `kit.contorno_texto(root, texto, area, fonte, z, altura, mm)` põe
  por baixo das letras uma camada de outra cor com o contorno de fora delas deslocado
  `mm` para fora (0,8 a 1,2 mm, `CONTORNO_MM`; 0 desliga). Texto claro em base clara
  volta a se ler sem trocar a paleta. O texto vai num plano em `z + altura`
  (`kit.plano_em(root, 'base + contorno')`), com os mesmos `texto`, `area`, `fonte` e
  proporção, e fica inteiro apoiado; o miolo do o e do a fica na cor da base. O
  deslocamento é feito no sólido (faces laterais de cada letra), não no offset de
  sketch: neste, letra de spline vizinha de outra (o m de "Bem-vindo" a 16 mm) ficava
  sem perfil, calada. Letra cujo offset falha tenta com 0,1 mm a menos até 0,8; o JSON
  traz `contorno_mm` (o que saiu) e `aviso_contorno`. Com contorno, o contraste é
  medido contra a cor do contorno. Exemplo na `placa_texto.py`: `CONTORNO_MM`,
  `CONTORNO_CAMADAS` (3 camadas) e `COR_CONTORNO`.
- Fontes: `kit.FONTES_ESTILO` dá a fonte por uso, todas medidas no Fusion com traço de
  0,8 mm ou mais a partir de 8 mm de letra: `padrao` Arial Black, `pesada` Segoe UI
  Black, `arredondada` Comic Sans MS Bold (lembrancinha), `condensada` Impact (nome
  longo, ~60 % da largura da Arial Black) e `stencil` Stencil (vem com o Office: sem
  ele, o Fusion recusa o nome com erro, não troca de fonte). ` Bold` no fim do nome
  liga o negrito. A Bahnschrift é recusada: o Fusion desenha, mas a extrusão falha.
  Fonte fora de `TRACO_FONTE` estima o traço pelo menor valor da tabela.
- Espaçamento: `texto_que_cabe()` e `texto_em_arco()` aceitam `espacamento`, em % do
  `characterSpacing` do Fusion (de −10 a 50; 10 abre ~0,08 × altura por vão). Nome
  curto em letra grande fica melhor com 5 a 15; na `placa_texto.py` é `ESPACAMENTO`.
- Na conferência, o Fusion com **Y para cima** mostra o topo da peça na vista
  `front`, não em `top`.

## Modelo novo

Mesmo esqueleto dos existentes: docstring dizendo slots e uso, bloco de
parâmetros entre as linhas `# ---`, a linha `HELPERS` e o `carregar_kit()`
copiados de um modelo existente (iguais em todos), `run(context)` que começa em
`kit = carregar_kit()`, abre documento com `kit.documento_novo()` e termina em
`app.activeViewport.fit()`. Função que serve a mais de um modelo vai para o kit. Rode no Fusion, valide com `ok: true`,
confira as vistas, acrescente a linha na tabela acima e só então faça o commit.
`tests/test_modelos.py` cobra o esqueleto.
