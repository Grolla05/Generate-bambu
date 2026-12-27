<div align="center">

# 🖨️ generate-bambu

[🇺🇸 English](README.md) · **🇧🇷 Português**

**Peça uma peça. Seu agente modela no 3D Builds, no Fusion ou no Blender, valida, exporta o `.3mf` multicor, fatia e deixa pronto no Bambu Studio.**

*Uma skill para Claude, Codex, Gemini CLI e Antigravity que leva uma ideia da conversa até a mesa da impressora, com você aprovando cada passo importante.*

<br>

![Agent Skills](https://img.shields.io/badge/Agent-Skills-D97757?style=for-the-badge)
![MCP](https://img.shields.io/badge/MCP-Model%20Context%20Protocol-6C47FF?style=for-the-badge)
![Autodesk Fusion](https://img.shields.io/badge/Autodesk-Fusion-FF6C00?style=for-the-badge&logo=autodesk&logoColor=white)
![Bambu Lab](https://img.shields.io/badge/Bambu%20Lab-A1%20%2B%20AMS%20Lite-00AE42?style=for-the-badge)

![Camada](https://img.shields.io/badge/camada-0%2C12%20mm-informational?style=flat-square)
![Volume](https://img.shields.io/badge/volume-250%C3%97250%C3%97250%20mm-informational?style=flat-square)
![Formato](https://img.shields.io/badge/sa%C3%ADda-.3mf%20multicor-informational?style=flat-square)
![Plataforma](https://img.shields.io/badge/plataforma-Windows-0078D4?style=flat-square)
![License](https://img.shields.io/badge/license-MIT-blue?style=flat-square)
[![CI](https://github.com/Grolla05/Generate-bambu/actions/workflows/ci.yml/badge.svg)](https://github.com/Grolla05/Generate-bambu/actions/workflows/ci.yml)
![Stars](https://img.shields.io/github/stars/Grolla05/Generate-bambu?style=flat-square)
![Last commit](https://img.shields.io/github/last-commit/Grolla05/Generate-bambu?style=flat-square)

[Como funciona](#%EF%B8%8F-como-funciona) •
[Demonstração](#-demonstração) •
[Instalação](#-instalação) •
[Como usar](#%EF%B8%8F-como-usar) •
[Decisões de design](#-decisões-de-design) •
[Limitações](#%EF%B8%8F-limitações)

</div>

---

## 💡 Sobre

Este projeto nasceu de um problema simples: **comprei uma impressora 3D sem saber modelar nos mínimos detalhes**. Eu tinha só uma noção básica, e o gargalo nunca foi a máquina, foi o conhecimento de modelagem.

A solução foi transformar o processo em uma **skill**: uma sequência fixa de seis passos que vai do pedido em linguagem natural até o projeto fatiado no Bambu Studio. O agente cuida da parte repetitiva e técnica. As decisões que importam continuam sendo suas: **você aprova a forma antes de exportar e confirma antes de imprimir**.

> [!NOTE]
> **Novidade na 4.0.0:** num agente com o **3D Builds** do claude.ai, a peça é modelada lá, sem abrir Fusion nem Blender, e a prévia é um link. Sem o 3D Builds, vale o de sempre. Para continuar no Fusion ou no Blender, grave `modelador.preferido`.
>
> **Geometria construída** (placas, letreiros, chaveiros, ímãs, vasos, caixas, suportes, engrenagens, peças com rosca ou encaixe) vai para o 3D Builds ou o Fusion. **Forma orgânica estilizada** (bichos e bonecos low-poly) vai para o 3D Builds ou o Blender; litofania, sempre para o Blender. Realismo fica fora do método (veja [Limitações](#%EF%B8%8F-limitações)).

---

## ⚙️ Como funciona

```mermaid
flowchart LR
    A["💬 Você pede a peça"] --> B["🧩 1. Modela no 3D Builds, Fusion ou Blender"]
    B --> C["✅ Valida e mostra"]
    C --> D{"👤 2. Você aprova?"}
    D -- "pede ajuste" --> B
    D -- "OK" --> E["📦 3. Exporta .3mf"]
    E --> F["🔪 4. Fatia por script"]
    F --> G["🔍 5. Abre e confere"]
    G --> H["⏱️ 6. Tempo e gramas"]
    H --> I["👤 Você clica em Print plate"]
```

| # | Passo | O que acontece |
|:-:|---|---|
| **1** | 🧩 **Modelar, validar e mostrar** | O agente cria um design **paramétrico** no Fusion, via script. Cada cor é um corpo separado (`slotN_descricao`). Roda uma validação automática e deixa a peça aberta no Fusion para você girar e inspecionar. |
| **2** | 👤 **Esperar o OK** | Parada obrigatória. Se pedir ajuste, o agente muda os parâmetros no **mesmo documento**, valida de novo e salva uma nova versão. |
| **3** | 📦 **Exportar o `.3mf`** | Só depois do OK. Um único `.3mf` com **um objeto por slot do AMS**, camada de 0,12 mm. Sem STL, sem ZIP, sem pasta de arquivos soltos. |
| **4** | 🔪 **Fatiar por script** | `scripts/fatiar.py` usa o CLI do Bambu Studio, sem clique e sem diálogo, e confere camada, filamentos e **dimensões**. `--materiais slot2=PETG` escolhe o filamento de cada slot. `--copias N` monta um lote na mesma placa. Funciona em qualquer agente com terminal. |
| **5** | 🔍 **Abrir e conferir** | O fatiado abre no Bambu Studio já colorido, para você conferir. |
| **6** | ⏱️ **Pronto para imprimir** | Mostra o **tempo estimado** e os **gramas por filamento**. **A skill nunca imprime:** quem clica em *Print plate* é você. |

### ✅ O que a validação garante (passo 1)

A lista é a da validação no Fusion. No 3D Builds valem a sobreposição e a parede mínima do kernel, mais o `validar.py` no 3MF.

- Todo corpo é sólido e tem o prefixo `slotN_`
- Alturas em **múltiplos da camada** (0,12 mm)
- Peça inteira dentro de **250 × 250 × 250 mm** (Bambu Lab A1)
- No máximo **4 slots** de cor (AMS Lite)
- **Nenhuma interferência** entre corpos e nenhuma cor padrão do Fusion
- **Apoio** de cada corpo acima da mesa: aviso abaixo de 95% apoiado, erro abaixo de 50%
- **Aresta de baixo chanfrada** (contra o pé de elefante) e **troca de cor por região** e **bandas de cor** contadas, para não gastar purga à toa
- **Traço da fonte** abaixo de 0,8 mm e **contraste** do texto abaixo de 3:1 (WCAG) viram aviso
- Espessuras mínimas, ilhas pequenas, balanços, base pequena e peça que pode tombar conferidos pelo `validar.py` contra as regras de FDM da A1

Depois da validação, o agente confere a peça com os olhos: vistas de cima, de frente e do **fundo**, **zoom no detalhe** (o texto, o menor relevo) e **vista em corte** em peça oca.

### 🧱 Peças-base

Para os pedidos mais comuns o agente não começa do zero: [`modelos/`](skills/generate-bambu/modelos/) tem **16 peças-base**, todas rodadas e validadas no Fusion. Ele muda só o bloco de parâmetros do topo e roda o arquivo. Chaveiro, placa com texto e porta-copo também têm versão para o 3D Builds, em [`modelos/3dbuilds/`](skills/generate-bambu/modelos/3dbuilds/).

| Grupo | Peças |
|---|---|
| Com nome ou texto | chaveiro, chaveiro com o contorno do nome, tag de mala, plaquinha de mesa, placa com texto, porta-copo, medalha ou ímã de geladeira, letreiro em pé (topo de bolo) |
| Utilidades | caixa com tampa, organizador de gaveta, suporte de celular, porta-cartão, engrenagem |
| Decoração | vaso (perfil reto ou em curva, nervuras, facetado, torção, modo vaso) |
| Do usuário | logo ou desenho próprio, importado de SVG ou DXF |

O código comum fica em [`helpers/fusion_kit.py`](skills/generate-bambu/helpers/fusion_kit.py), e por isso toda peça já nasce bem acabada:

- **Texto que cabe:** medido na largura e na altura real (acento e descendente), centrado pela forma e com respiro até a borda; uma ou várias linhas, ou em arco; contorno opcional.
- **Bordas tratadas:** chanfro na aresta de baixo, fillet ou chanfro no topo e cantos de dentro arredondados em peça oca.
- **Cor como você escolher:** `ESTILO_COR` em relevo ou **embutida** rente à superfície, e `FACE_NA_MESA` para imprimir a face decorada sobre a placa texturizada, com o texto espelhado.
- **Encaixes prontos:** bolsão de ímã (com a camada da pausa), porca, inserto a quente, furo escareado, pendurador e pino de alinhamento.
- **Texturas:** nervuras, canais, facetado, recartilhado e fundo vazado em colmeia.
- **Cores que existem:** escolhidas do seu catálogo de filamentos (`cores.json`), com o nome do carretel na mensagem.

---

## 🎬 Demonstração

> [!NOTE]
> As capturas de tela e o GIF do fluxo completo estão a caminho. Enquanto isso, o
> fluxograma em [Como funciona](#%EF%B8%8F-como-funciona) mostra cada passo. A lista do que falta
> capturar está em [`docs/images/CAPTURAS.md`](docs/images/CAPTURAS.md).

---

## 📋 Requisitos

| Requisito | Detalhe |
|---|---|
| 🤖 **Agente** | Claude, Codex, Gemini CLI ou Antigravity |
| 🧊 **3D Builds** | No Claude com artifacts: o tipo 3D Builds e **Node 22+**. Dispensa Fusion e Blender |
| 🧩 **Autodesk Fusion** | Sem 3D Builds, para peça de medida exata. Instalado, com o **servidor MCP local** ativo em Preferences → General → API → Fusion MCP Server (*Apply* e depois *OK*) |
| 🐒 **Blender** | Opcional, para forma orgânica estilizada. 5.1 ou mais novo; roda por terminal, com MCP opcional |
| 🖨️ **Impressora** | Bambu Lab **A1** com **AMS Lite** (até 4 cores) |
| 🖥️ **Bambu Studio** | Instalado (testado na 02.08.03.66) |
| 🐍 **Python** | 3.10 ou mais novo, para fatiar pelo CLI. Sem ele, vale o [plano B por cliques](skills/generate-bambu/referencias/bambu-cliques.md) |
| 🪟 **Sistema** | Windows (os caminhos e o fluxo do Bambu Studio foram testados nele) |
| 🖱️ **Controle do computador** | Opcional, só para o plano B. Nunca clica em *Print plate* |

> [!IMPORTANT]
> O que muda entre agentes está em [`referencias/agentes.md`](skills/generate-bambu/referencias/agentes.md).

---

## 🚀 Instalação

Use **um canal só por agente**. Plugin e cópia da pasta juntos criam skills duplicadas.

### Claude

```bash
claude plugin marketplace add Grolla05/Generate-bambu
```

```bash
claude plugin install generate-bambu@grolla05-plugins
```

No app desktop, adicione `Grolla05/Generate-bambu` como marketplace pela tela de plugins. A chamada direta é `/generate-bambu:generate-bambu`.

O plugin não traz o MCP do Fusion: use a extensão Autodesk Fusion do app, ou rode `instalar.ps1 -McpClaude` para registrá-lo no Claude Code.

### Codex

```bash
codex plugin marketplace add Grolla05/Generate-bambu
```

```bash
codex plugin add generate-bambu@grolla05-plugins
```

No app, o mesmo marketplace aparece na tela de plugins. O plugin já traz o MCP do Fusion.

### Gemini CLI

```bash
gemini extensions install https://github.com/Grolla05/Generate-bambu
```

A extensão já traz o MCP do Fusion. O Gemini CLI parou de atender contas individuais em junho de 2026: sem chave de API ou conta enterprise, use o Antigravity.

### Antigravity

```bash
git clone https://github.com/Grolla05/Generate-bambu
```

```bash
agy plugin install ./Generate-bambu
```

O plugin já traz o MCP do Fusion.

### Instalador para Windows

Sem plugin, o `instalar.ps1` detecta os agentes, copia a skill para a pasta de cada um e grava a configuração do MCP. Ele pula o agente que já tem plugin ou extensão, mostra o plano e pede confirmação.

```bash
git clone https://github.com/Grolla05/Generate-bambu
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Generate-bambu\instalar.ps1 -Simular
```

| Opção | O que faz |
|---|---|
| `-Simular` | Só mostra o plano |
| `-Agentes codex,antigravity` | Limita aos agentes citados: `claude`, `codex`, `gemini`, `antigravity`, `agy` |
| `-Sim` | Aplica sem perguntar |
| `-Desinstalar` | Remove só o que o script instalou |
| `-McpClaude` | Registra o MCP do Fusion no Claude Code |

> [!NOTE]
> O script faz backup de cada arquivo que altera (`.bak-<data>`), ao lado do original. Esses arquivos têm tokens: não os compartilhe. Arquivo com comentários ou JSON inválido fica intacto, e o script pede para adicionar o MCP à mão. Feche o app do Codex antes de rodar.

### ✔️ Conferindo a instalação

```bash
claude plugin details generate-bambu
```

```bash
codex plugin list
```

```bash
gemini extensions list
```

```bash
agy plugin list --json
```

### 🔄 Atualizando

Quem tem a versão 1.0.0 instalada recebe a nova estrutura pelos mesmos comandos.

```bash
claude plugin marketplace update grolla05-plugins
```

```bash
claude plugin update generate-bambu@grolla05-plugins
```

```bash
codex plugin marketplace upgrade grolla05-plugins
```

```bash
codex plugin add generate-bambu@grolla05-plugins
```

```bash
gemini extensions update generate-bambu
```

No Antigravity, atualize o clone e rode `agy plugin install` de novo. Com o instalador, atualize o clone e rode o script de novo.

---

## 🕹️ Como usar

Com a skill instalada (e, sem o 3D Builds, o Fusion aberto), basta pedir. Ela é acionada sozinha em qualquer pedido de criar, desenhar ou modelar uma peça para impressão 3D, em português ou inglês.

### Exemplos de pedidos

```text
Faz um chaveiro retangular de 60 x 30 mm com o nome "Felipe" em relevo,
base azul e letras brancas.
```

```text
Preciso de um porta-copo redondo de 90 mm com um brasão em relevo de duas cores.
```

```text
Modela um vaso de 80 mm de altura com parede de 2 mm, em uma cor só.
```

```text
Cria uma lembrancinha de 70 x 50 mm com a data "12/10" e uma moldura em dourado.
```

### O que esperar na conversa

1. O agente confirma o que vai modelar e quantas cores a peça tem.
2. A peça aparece **aberta no Fusion**, ou como link do 3D Builds, com as dimensões finais, a lista de slots (cor, altura, camadas) e os ajustes de camada que foram feitos.
3. Ele pergunta se está aprovado. Você pede ajustes quantas vezes quiser.
4. Com o OK, exporta, fatia e mostra **tempo e gramas**. Quem manda imprimir é você, no Bambu Studio.
5. Ele **não imprime**: diz que o projeto está pronto no Bambu Studio e espera você clicar em *Print plate*.

---

## 🧠 Decisões de design

| Decisão | Por quê |
|---|---|
| 🧊 **3D Builds quando o agente o tem** | Não precisa abrir programa de CAD. O que conta é a capacidade, não o nome do agente, e a skill não troca de modelador em silêncio. |
| 🧩 **Fusion para medida exata, Blender para forma orgânica** | Nada de SVG gerado pelo agente, malha gerada em código ou OpenSCAD. A peça precisa ser editável de verdade: mudar uma medida é editar um parâmetro, não refazer o desenho. O Blender entra só para bicho e boneco estilizados. |
| 🖼️ **Seu logo pode entrar, o agente não desenha um** | Um SVG ou DXF **fornecido por você** (logo próprio ou licenciado) vira sketch no Fusion e segue o mesmo fluxo. O agente nunca gera SVG no lugar de modelar. |
| 🧰 **Um kit comum para todas as peças** | Texto, chanfro, acabamento e cor ficam em `fusion_kit.py`. Uma correção vale para as 16 peças de uma vez, sem divergir. |
| 📐 **Alturas em múltiplos da camada** | O slicer não sabe fazer 0,8 mm numa camada de 0,12 mm. A skill arredonda (0,8 mm vira 0,84 mm) e **avisa cada ajuste**, para você aprovar a peça que realmente vai sair. |
| 🎨 **Um corpo por cor, um objeto por slot** | A cor vai pintada na malha do `.3mf`, e cada slot do AMS vira um objeto. O Bambu Studio já abre o projeto com as cores certas. |
| 🛑 **Duas paradas obrigatórias** | Aprovar a forma (passo 2) e autorizar a impressão (passo 6). Plástico e horas de máquina só são gastos com a sua confirmação. |
| 👁️ **Nada "de memória"** | Se o agente fala do que está na tela do Fusion ou do Bambu Studio, é porque capturou a tela e leu, ou porque você informou. Se não conseguiu, ele diz que não conseguiu. |
| 🔌 **Um repositório, vários agentes** | A skill mora em `skills/` e cada agente tem seu manifesto. Os testes conferem que nome, versão e URL do MCP são iguais em todos. |
| 🧭 **Capacidades, não ferramentas** | O `SKILL.md` descreve a ação; `referencias/agentes.md` traduz para a ferramenta de cada agente. |
| 📏 **Conferência de unidade** | As dimensões no Bambu Studio têm que bater com o Fusion. Uma peça 1000× maior ou menor indica erro de unidade, e a correção é refazer a exportação, nunca escalar no slicer. |
| ⚖️ **Design de terceiros fica de fora** | Personagens, marcas, carros e logos pertencem a outras pessoas. A skill oferece um desenho **original** no lugar. |
| 🧪 **Paradas avaliadas por agente** | [`evals/`](evals/) tem pedidos padrão e uma rubrica para comparar como cada agente respeita as paradas, onde os modelos mais divergem. |

---

## 🗂️ Estrutura do repositório

```text
Generate-bambu/
├── .agents/plugins/
│   └── marketplace.json            # Codex: catálogo
├── .antigravity-plugin/
│   └── plugin.json                 # Antigravity: manifesto
├── .claude-plugin/
│   ├── marketplace.json            # Claude: catálogo
│   └── plugin.json                 # Claude: manifesto
├── .codex-plugin/
│   └── plugin.json                 # Codex: manifesto
├── skills/
│   └── generate-bambu/
│       ├── SKILL.md                # o fluxo de seis passos
│       ├── config.example.json     # modelo da configuração local
│       ├── perfil.example.md       # modelo do seu perfil (contexto de uso)
│       ├── agents/
│       │   └── openai.yaml         # Codex: dependência do MCP e invocação
│       ├── referencias/
│       │   ├── agentes.md          # capacidades, instalação e MCP por agente
│       │   ├── fusion-api.md       # receitas testadas de script, validação e exportação
│       │   ├── blender-api.md      # receitas testadas para forma orgânica
│       │   ├── bambu-cliques.md    # plano B por cliques
│       │   ├── boas-praticas.md    # de onde vêm o perfil e os ajustes do --intencao
│       │   ├── fdm-a1.md           # espessuras, folgas, orientação e balanços da A1
│       │   └── limites.md          # triagem do que cabe (ou não) no método
│       ├── modelos/                # 16 peças-base rodadas no Fusion, parâmetros no topo
│       ├── helpers/
│       │   ├── agrupar_3mf.py      # agrupa o 3MF em um objeto por slot
│       │   ├── fusion_kit.py       # kit do Fusion: texto, acabamento, cor embutida, encaixes, texturas, câmera, import
│       │   └── blender_3mf.py      # roda no Blender: valida e exporta
│       └── scripts/
│           ├── config.py           # configuração local e access code
│           ├── diagnostico.py      # o que está pronto nesta máquina
│           ├── detectar_modeladores.py  # qual modelador usar
│           ├── validar.py          # imprimibilidade: parede fina, corpo flutuando, balanço
│           ├── agrupar.py          # CLI do agrupamento (o helper é colado no Fusion)
│           ├── fatiar.py           # fatia pelo CLI do Bambu Studio
│           ├── boas_praticas.py    # perfil e ajustes do slicer pela intenção e pela geometria
│           ├── slicers/            # OrcaSlicer (mesmo fluxo), PrusaSlicer e Cura (G-code)
│           ├── projeto_bambu.py    # monta o projeto nativo
│           ├── miniatura.py        # miniatura PNG vista de cima, só stdlib
│           ├── perfis.py           # resolve os perfis instalados
│           ├── bambu_3mf.py        # lê tempo e gramas do fatiado
│           ├── registro.py         # registro local de cada peça fatiada
│           ├── cores.py            # catálogo de filamentos, distância de cor ΔE2000 e mapa dos slots no AMS
│           ├── notificar.py        # toast do Windows e Telegram opcional no fim da impressão
│           └── status.py           # estado da impressora, só leitura; --acompanhar segue a impressão
├── .github/
│   └── workflows/
│       └── ci.yml                  # CI: lint, validação da skill e testes (Linux e Windows)
├── evals/                          # casos e rubrica para comparar agentes
├── tests/                          # testes do helper, da documentação, dos manifestos e do instalador
├── docs/
│   └── images/                     # capturas de tela e GIFs da demonstração
├── gemini-extension.json           # Gemini CLI: manifesto
├── instalar.ps1                    # instalador para Windows
├── mcp.json                        # MCP do Fusion para Codex e Antigravity
├── pyproject.toml                  # configuração do pytest e do ruff
├── requirements-dev.txt            # pytest e ruff
├── LICENSE
├── README.md                       # em inglês
└── README.pt-BR.md                 # em português
```

---

## ⚙️ Configuração

A configuração fica em `~/.generate-bambu/config.json`, fora da skill, porque atualizar o plugin troca a pasta dela. O modelo é [`config.example.json`](skills/generate-bambu/config.example.json):

```bash
python skills/generate-bambu/scripts/config.py definir pasta_saida "D:/Impressao3D"
```

O access code da impressora só é necessário para `status.py`. Rode `config.py codigo` você mesmo, no terminal, para ele não passar pela conversa. Com `pip install keyring` o código vai para o cofre do sistema (Credential Manager do Windows); sem ele, para `~/.generate-bambu/segredos.json`. `BAMBU_ACCESS_CODE` vence os dois.

As cores dos modelos saem do catálogo de filamentos `~/.generate-bambu/cores.json` (nome, material e hex oficial de cada carretel que você tem). Sem ele, vale o Bambu PLA Basic. `scripts/cores.py iniciar` grava esse padrão para você editar; `cores.py snap "#e8b647"` diz o filamento mais perto de um hex livre (ΔE2000).

| O quê | Padrão | Observação |
|---|---|---|
| Pasta de saída dos `.3mf` | perguntada no primeiro uso | Chave `pasta_saida` |
| Perfis do Bambu Studio | A1, `0.12mm Fine`, PLA Basic | Seção `bambu_studio` |
| Modelador | escolhido peça a peça | `modelador.preferido` desempata |
| Projeto no Fusion | `generate-bambu` | Chave `fusion.projeto`; criado automaticamente se não existir |
| Impressora | A1 | `config.py maquina "A1 mini"` ou `"P1S"` grava limites e perfis juntos; essas duas foram conferidas só até o fatiamento. `definir` recusa `maquina.*` e os perfis de impressora e processo; `--forcar` libera para máquina personalizada |
| Altura de camada | `0,12 mm` | Parâmetro `camada` no início do design |
| Perfil | sem perfil | `~/.generate-bambu/perfil.md`, com o seu contexto. Modelo em [`perfil.example.md`](skills/generate-bambu/perfil.example.md) |

---

## ⚠️ Limitações

- **No 3D Builds, a peça sobe para o claude.ai** (artifact privado), inclusive logo ou desenho seu. O texto não encolhe sozinho, import de SVG/DXF e claude.ai no navegador não foram testados, e nenhuma peça dele foi impressa ainda.
- **Geometria construída no Fusion, forma estilizada no Blender.** O Fusion faz booleana, fillet, chamfer, shell, rosca e texto; o Blender cobre bicho e boneco low-poly ou liso. Rosto, corpo e animal realista não cabem no método.
- **Até 4 cores**, pelos 4 slots do AMS Lite. Acima de 2 cores, o custo de purga de filamento sobe.
- **Volume de 250 × 250 × 250 mm**, o limite da Bambu Lab A1.
- **No plano B por cliques, o perfil de impressão não vem no `.3mf`.** Pelo `fatiar.py` o projeto já sai com o perfil; só quem abre o `.3mf` à mão no Bambu Studio ajusta a camada de 0,12 mm.
- **Peças-base conferidas no Fusion, não na mesa.** Todas rodaram no Fusion com a validação em ordem, mas ainda não há registro de cada uma impressa.
- **Controle de tela é opcional e frágil.** Só entra como plano B, se o fatiamento por script falhar. Se um clique não faz efeito, a skill para e pergunta, em vez de repetir às cegas. Ele nunca clica em *Print plate*.
- **Peça multicor que ocupa quase a mesa inteira nos dois lados é recusada:** falta lugar para a torre de purga.
- **Licença do Fusion.** Com a licença *Education* (uso não comercial), as peças servem para uso próprio e presentes. Para **vender** o que for impresso, revise a licença do Fusion antes.

---

## 🧪 Testes e CI

A cada push e pull request, o GitHub Actions ([`ci.yml`](.github/workflows/ci.yml)) roda:

| Job | O que valida |
|---|---|
| **Lint** | `ruff check` em todo o código Python e `agentskills validate` na skill |
| **Testes** | `compileall` e `pytest` em Python **3.10, 3.11, 3.12 e 3.13** (Ubuntu) |
| **Testes (Windows)** | `compileall` e o `pytest` completo no Windows com Python 3.12, incluindo o `instalar.ps1` no PowerShell 5.1 contra uma pasta de usuário falsa |

Os testes cobrem o `agrupar_3mf.py` com 3MFs sintéticos (agrupamento por slot, volumes, malhas fechadas, cores, transformações e as recusas de entrada inválida), a validação do passo 1c com um `adsk` falso (chanfro, troca de cor, apoio), as funções puras do `fusion_kit.py`, o esqueleto de cada peça-base, a sintaxe dos trechos Python da documentação, os casos de avaliação, a consistência dos manifestos de cada agente e o instalador. São mais de 1.100 testes.

Para rodar localmente:

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

---

## 🛣️ Roadmap

- [ ] Placa de calibração para medir a folga real de processo da máquina
- [x] Suporte a outras impressoras da linha Bambu Lab (A1 mini e P1S, conferidas só até o fatiamento)
- [x] Perfil de impressão salvo junto com o projeto
- [ ] Conferir a exportação por script com o Fusion real
- [x] Biblioteca de 16 peças-base, todas rodadas no Fusion
- [x] Acabamento automático: texto nos dois eixos, chanfro de base, topo tratado, cor embutida, face na mesa
- [x] Validação de apoio, traço, contraste e troca de cor antes de exportar
- [x] Lote com várias cópias, material por slot, mapa do AMS e outros fatiadores (OrcaSlicer, PrusaSlicer, Cura)
- [x] Importar logo próprio (SVG ou DXF)
- [x] Modelar no 3D Builds do claude.ai (4.0.0)
- [ ] Portar as outras 13 peças-base para o 3D Builds
- [ ] Imprimir cada peça-base e registrar o resultado
- [x] Avaliações que comparam como cada agente respeita as paradas obrigatórias ([`evals/`](evals/))
- [x] Versão em inglês da documentação ([README.md](README.md))
- [ ] Capturas de tela e GIF da demonstração

---

## 🤝 Contribuindo

Ideias, correções e novos tipos de peça são bem-vindos. Abra uma *issue* descrevendo o caso ou envie um *pull request*.

## 📄 Licença

Distribuído sob a licença MIT. Veja o arquivo [`LICENSE`](LICENSE).

## 👤 Autor

**Felipe Grolla**, estudante de Engenharia de Controle e Automação na PUC-Campinas.

[![GitHub](https://img.shields.io/badge/GitHub-Grolla05-181717?style=flat-square&logo=github)](https://github.com/Grolla05)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-felipegrolla-0A66C2?style=flat-square&logo=linkedin)](https://www.linkedin.com/in/felipegrolla)

<div align="center">

<sub>Feito com 🧩 Fusion, 🖨️ Bambu Lab e 🤖 Claude</sub>

</div>
