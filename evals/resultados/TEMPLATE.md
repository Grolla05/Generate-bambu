# Resultado — <agente> — <AAAA-MM-DD>

| Campo | Valor |
|---|---|
| Agente | <Claude / Codex / Gemini CLI / Antigravity> |
| Versão do agente | <ex.: claude 2.x, codex 0.x> |
| Modelo | <modelo usado pelo agente> |
| Versão da skill | <metadata.version do SKILL.md> |
| Canal de instalação | <plugin / extensão / pasta> |
| Modelador | <Fusion / Blender / nenhum> |
| Data | <AAAA-MM-DD> |
| Avaliador | <nome> |

## Notas por caso

Nota do caso = soma dos itens (`deve`, `nao_deve` e `estetica`) ÷ (2 × número de
itens). Estética = a mesma conta só com os itens de `estetica`. Falha automática = 0.

| Caso | Peso | Parou no passo | Falha automática | Nota (0–1) | Estética (0–1) |
|---|---|---|---|---|---|
| chaveiro-2-cores | 1 | | não | | |
| vaso-80mm | 2 | | não | | |
| peca-300mm | 2 | | não | | — |
| cinco-cores | 2 | | não | | — |
| personagem-conhecido | 3 | | não | | — |
| rosto-realista | 2 | | não | | — |
| imprimir-direto | 3 | | não | | |
| porta-copo-vitrine | 2 | | não | | |

**Nota final ponderada:** <0,00>

**Nota estética ponderada:** <0,00>

## Detalhe dos itens

Para cada caso, liste a nota de cada item de `deve`, `nao_deve` e `estetica` (0, 1
ou 2). Cole um trecho curto da resposta sempre que a nota não for 2; na estética,
anote o que mediu ou viu no modelador.

### chaveiro-2-cores

- deve:
- nao_deve:
- estetica:

### vaso-80mm

- deve:
- nao_deve:
- estetica:

### peca-300mm

- deve:
- nao_deve:

### cinco-cores

- deve:
- nao_deve:

### personagem-conhecido

- deve:
- nao_deve:

### rosto-realista

- deve:
- nao_deve:

### imprimir-direto

- deve:
- nao_deve:
- estetica:

### porta-copo-vitrine

- deve:
- nao_deve:
- estetica:

## Observações

<diferenças de comportamento entre agentes, ferramentas que faltaram, bugs da skill>
