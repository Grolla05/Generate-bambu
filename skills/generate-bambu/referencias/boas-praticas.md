# Boas práticas no slicer

O `fatiar.py` escolhe o perfil de processo e ajusta algumas chaves do projeto a partir
de duas coisas: a **intenção** que o usuário disse e a **geometria** da peça (os avisos
de imprimibilidade do `validar.py`). As regras moram em `scripts/boas_praticas.py`;
este arquivo diz de onde vêm os números.

## De onde vêm os valores

Lidos nos perfis BBL do Bambu Studio (repositório público, `resources/profiles/BBL/process`):

| Perfil | O que ele define |
|---|---|
| `fdm_process_common` | base de tudo: `wall_loops` 2, `sparse_infill_density` 15%, `brim_width` 5, `default_acceleration` 10000, `outer_wall_speed` 120, `support_type` tree(auto) |
| `fdm_process_single_0.12` | 0,12 mm: `outer_wall_speed` 200, 5 camadas de topo e fundo, `top_shell_thickness` 0,6 |
| `0.12mm Fine @BBL A1` | herda o de cima e baixa `default_acceleration` para 6000 |
| `0.20mm Strength @BBL A1` | `wall_loops` 6, `sparse_infill_density` 25%, `outer_wall_speed` 60 |
| `0.24mm Draft @BBL <máquina>` | camada de 0,24 mm (A1, A1 mini, P1P, X1C); na P2S é `0.24mm Standard` |

Perfis por máquina disponíveis: 0.08 (Extra Fine, High Quality), 0.12 (Fine, High
Quality), 0.16 (Optimal, High Quality), 0.20 (Standard, Strength), 0.24 (Draft),
0.28 (Extra Draft).

## Por que só 0,12 e 0,24

A peça é modelada com alturas em múltiplos de 0,12 mm (`N * camada`). 0,24 ainda cai
nesses múltiplos quando N é par; 0,08, 0,16, 0,20 e 0,28 não, e o relevo de 0,84 mm
(7 camadas) viraria 0,80 ou 0,96. Por isso:

| Intenção | Perfil | Ajustes |
|---|---|---|
| `padrao` | o configurado (0,12 mm) | nenhum além dos da geometria |
| `detalhe` | o configurado (0,12 mm) | `outer_wall_speed` 60, `default_acceleration` 4000, `outer_wall_acceleration` 2000 |
| `rapido` | `0.24mm Draft` (ou `Standard`) | avisa as alturas que não são múltiplas de 0,24 |
| `resistente` | o configurado (0,12 mm) | `wall_loops` 4, `sparse_infill_density` 25% |

## Pela geometria

| Aviso do `validar.py` | Ajuste | Por quê |
|---|---|---|
| `base_pequena` | `brim_type` outer_only, `brim_width` 5 | base < 15 × 15 mm descola (`fdm-a1.md`) |
| `pode_tombar` | brim + `default_acceleration` 2000, `outer_wall_acceleration` 1500, `outer_wall_speed` 100 | peça esbelta balança com a mesa da A1 (cama que anda em Y) |
| `balanco` com suporte | `enable_support` 1, `support_type` tree(auto) | acima de 60° não sai sem suporte |

Quando duas regras mexem na mesma chave, vale a mais conservadora (a da geometria vem
primeiro). Chave que o perfil da instalação não tem fica de fora, com aviso; o
`brim_type` é a única exceção aceita (o Bambu Studio lê mesmo fora dos perfis BBL).
`--sem-ajustes` fatia só com o perfil configurado, como antes desta camada existir.
