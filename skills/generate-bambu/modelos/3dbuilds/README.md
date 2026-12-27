# Peças-base no 3D Builds

Versões em Partdown de três modelos do Fusion. Cada pasta é um design: copie os arquivos
para o `project/` do artifact com `.txt` no fim, mude os `param` e o texto, e siga
`referencias/3dbuilds.md`.

Construídas, conferidas, exportadas, validadas e fatiadas em 27/12/2026, com os valores
padrão. **Nenhuma foi impressa.**

| Pasta | Peça | Cores | Mude | Fatiado padrão |
|---|---|---|---|---|
| `chaveiro/` | placa 60 × 30 mm com furo e nome em relevo | placa; nome | `largura`, `altura`, `furo`, `margem`, `letra`, o texto em `nome.part` | 22 min, 5,8 g |
| `placa_texto/` | letreiro 150 × 50 mm com moldura | placa; moldura e texto | `largura`, `altura`, `letra`, o texto em `texto.part` | 46 min, 19 g |
| `porta_copo/` | disco Ø90 com anel em relevo e texto rente | disco; anel e texto | `diametro`, `letra`, o texto em **`base.part` e `texto.part`** | 48 min, 19,4 g |

## O texto não encolhe sozinho

Os modelos do Fusion reduzem o texto até caber; aqui não. Depois de construir, compare a
linha `"nome": about x ... , y ...` (ou `"texto"`) com o espaço livre e ajuste `letra`:

- chaveiro: à direita do furo, `x` de `-largura/2 + 2*margem + furo` a `largura/2 - margem`;
- placa: dentro da moldura, com 4 mm de folga (`x` até ±66 e `y` até ±16 no tamanho padrão);
- porta-copo: dentro do anel, com 4 mm de folga.

Texto com acento ou descendente muda o centro na vertical: olhe a vista de topo. No
porta-copo, `min_wall >= 0.8 mm` falha em `texto.part` com 0,48 mm, que é a profundidade do
embutido (4 camadas): confira o traço pelo `validar.py`.

## O que só o modelo do Fusion tem

Face na mesa (`FACE_NA_MESA`), contorno do texto (`CONTORNO_MM`), texto em arco
(`TEXTO_ARCO`), escolha entre relevo e embutido e o aviso de contraste. Pedido que precise
disso: faça à mão na Partdown ou pergunte se pode usar o Fusion.
