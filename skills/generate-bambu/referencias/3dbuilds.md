# 3D Builds — a peça no claude.ai

Quando `detectar_modeladores.py --builds-3d` devolve `3dbuilds`, a peça é modelada no
3D Builds, o tipo de artifact de CAD do claude.ai. A linguagem é a Partdown: arquivos de
texto, uma peça por `.part` e a montagem em `main.asm`.

O exemplo e os comandos daqui foram conferidos em 27/12/2026, no Claude Code com Node 24.
Não foram testados: claude.ai no navegador e import de SVG/DXF no 3D Builds.

---

## O guia do tipo vale, menos onde esta skill manda

Leia as instruções na hora, com `describe_type` (ou `create_from_type`, que já as devolve),
e siga o que dizem sobre criar o artifact, baixar o kernel, construir e salvar. Elas mudam a
cada versão do 3D Builds: **não copie o guia, os checksums nem o kernel para este
repositório.** Se um comando daqui for recusado, vale o `--help` da versão atual.

O que esta skill proíbe ou exige vale mais que o guia:

- **Passo 2 continua sendo parada.** A página deixa exportar a qualquer hora (Share >
  Export), mas o `.3mf` do fluxo só sai depois do OK.
- **Você nunca imprime.** Não use `--help send`, nem conector ou programa que fale com a
  impressora.
- **Triagem (passo 0) antes de criar o artifact:** design de terceiro não vira modelo.
- **Não faça, salvo se o usuário pedir:** o esboço do começo (`sketch-*.txt`), as abas
  *Try it* e *Build it* e a entrega do trabalho a agentes de fundo. O guia pede, mas este
  fluxo vai da modelagem direto à parada do passo 2. Escopo e segurança do guia continuam.

Precisa de Node 22+. Os arquivos sobem para um artifact privado no claude.ai: diga isso
antes de subir logo ou foto do usuário.

---

## Contrato

- **Cada cor é uma peça** (`.part`), com `color "#rrggbb"` de um filamento do catálogo
  (`cores.py`, passo 0 item 3).
- **As peças de um mesmo objeto** levam
  `made by print(multicolor: true, piece: "<nome>", layer: 0.12 mm)`. Um `piece` diferente
  é um objeto separado na placa. Peça de uma cor só não leva `multicolor`.
- **Alturas em múltiplos da camada:** `let camada = 0.12 mm` e `extrude(plano, 25 * camada)`.
  A cor de cima começa no topo da base: `sketch ... on xy(25 * camada)`.
- **Mesmas coordenadas em todas as peças.** Cada `.part` declara
  `frame origem = place(origin: [0, 0, 0], z: [0, 0, 1])`, e o `main.asm` junta todas ao
  mesmo frame.
- **O slot não vem do nome.** O exportador dá um extrusor a cada cor e diz qual é qual;
  `agrupar.py` usa essa linha. Não prometa ao usuário a ordem dos slots antes de exportar.
- **No máximo `maquina.slots` cores por placa.** Com mais cores, faça uma subassembly por
  placa (`placa1.asm`, `placa2.asm`), usadas pelo `main.asm`, e exporte uma de cada vez.

---

## Exemplo — chaveiro de nome em duas cores

`base.part`:

```partdown
partdown 3
part "Base" {
  material "PLA"
  color "#0a2989"
  made by print(multicolor: true, piece: "chaveiro", layer: 0.12 mm, walls: 3, infill: 20)
  let camada = 0.12 mm
  // Placa arredondada com o furo da argola à esquerda
  sketch plano on xy {
    contorno = rect(60 mm, 22 mm, corner: 6 mm) - circle(d: 4.5 mm, center: [-24 mm, 0])
  }
  base = extrude(plano, 25 * camada)
  // Chanfro embaixo, contra o pé de elefante
  chanfro = chamfer(edges(base.bottom, base.sides), 0.5 mm)
  frame origem = place(origin: [0, 0, 0], z: [0, 0, 1])
}
```

`nome.part`:

```partdown
partdown 3
part "Nome" {
  material "PLA"
  color "#ffffff"
  made by print(multicolor: true, piece: "chaveiro", layer: 0.12 mm, walls: 3, infill: 20)
  let camada = 0.12 mm
  // Nome em relevo sobre o topo da base
  sketch plano on xy(25 * camada) {
    letras = text("ANA", height: 11 mm, font: bold, at: [5 mm, -5.5 mm], align: center)
  }
  relevo = extrude(plano, 7 * camada)
  frame origem = place(origin: [0, 0, 0], z: [0, 0, 1])
}
```

`main.asm`:

```partdown
partdown 3
assembly "Chaveiro" {
  use base = part("base.part")
  use nome = part("nome.part")
  frame zero = place(origin: [0, 0, 0], z: [0, 0, 1])
  joint a = fixed(zero, base.origem, same_way: true)
  joint b = fixed(zero, nome.origem, same_way: true)
}
```

No artifact, cada arquivo vai em `project/` com `.txt` no fim (`project/base.part.txt`).

Letras soltas numa peça fazem o construtor avisar `The finished part is N separate pieces`.
Para texto em relevo o aviso é esperado: cada letra se apoia na base, e o exemplo exportou,
agrupou e fatiou assim. Qualquer outro aviso desse tipo é peça solta de verdade.

### Contorno seguindo a letra

`offset` do texto contorna cada letra; `offset(offset(s, 8 mm), -5 mm)` dá 3 mm de borda e
fecha frestas e miolos pequenos. Miolo grande (o do "C") pode sobrar aberto: some um
`circle` ali e olhe a vista de baixo.

```partdown
letra = text("C", height: 34 mm, font: bold, at: [0, 0], align: center)
contorno = offset(offset(letra, 8 mm), -5 mm) + circle(d: 16 mm, center: [0, 17 mm])
```

---

## Comandos

`cad` é o script que o guia do tipo manda criar (ele confere o `cli.mjs` antes de rodar).

### Construir, ver e conferir (passos 1c e 1d)

```
cad <root>/project --picture <root>/look.png
cad <root>/project --check "no_collisions(sweep: [])"
cad <root>/project --only nome.part --check "min_wall >= 0.8 mm"
cad <root>/project --section y=0mm --picture <root>/corte.png
cad <root>/project --show nome --view top --picture <root>/detalhe.png
```

`--picture` traz iso, fundo, frente e topo: olhe os itens do 1d do `SKILL.md`. O zoom no
detalhe é o `--show` com o nome da peça na montagem: o quadro se ajusta ao que aparece.
Não há zoom para um pedaço de uma peça grande; se o detalhe ficar pequeno demais para
julgar, diga e peça para o usuário olhar no link. UNKNOWN num check não é aprovação. A
prévia do usuário é o link do artifact.

### Exportar (passo 3, só depois do OK)

```
cad <root>/project --3mf <pasta>/peca.bruto.3mf
```

`--3mf` não aceita `--only`; para uma placa, use `--body placa1`. O comando termina com uma
linha como `in these filaments: 1 is #0a2989, 2 is #ffffff.` Passe-a adiante:

```
python scripts/agrupar.py <pasta>/peca.bruto.3mf <pasta>/peca.3mf --cores "1 is #0a2989, 2 is #ffffff"
```

Depois, `scripts/validar.py` no `.3mf` final (paredes, apoio, balanço) e o passo 4 como
sempre, com `fatiar.py`. Item com `nivel: "erro"` no validar: corrija a peça, peça o OK de
novo e exporte outra vez.
