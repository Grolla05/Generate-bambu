# Fusion via MCP — receitas testadas

Consulta. Pule para a seção que a peça pede. Tudo aqui foi rodado no Fusion
do usuário (versão 2705, Python 3.14) pelo `fusion_mcp_execute`.

Peça inteira pronta para chaveiro, porta-copo, placa com texto, vaso e caixa com
tampa: `modelos/`, com parâmetros no topo. Parta dela quando o pedido casar.

---

## Contrato do script

- `featureType: "script"`, código em `object.script`.
- **Precisa definir `run(context)`.** Código só no nível do módulo dá
  `NameError: name 'run' is not defined`.
- `print()` volta em `message`. Erro volta com traceback em `error`.
- Script que só lê o design: `readOnly: true` (roda mesmo com diálogo aberto,
  e o MCP recusa qualquer escrita).
- **A unidade interna da API é centímetro.** Ponto `Point3D.create(3, 1.5, 0)`
  é 30 × 15 mm. Volume volta em cm³ (× 1000 → mm³). Para não errar, passe
  distância como texto: `ValueInput.createByString('2.04 mm')` ou o nome de um
  parâmetro (`'base'`).
- Cada script é uma transação: `fusion_mcp_update → undo` desfaz o script
  inteiro.

```python
import adsk.core, adsk.fusion, json

def run(context):
    app = adsk.core.Application.get()
    des = adsk.fusion.Design.cast(app.activeProduct)
    root = des.rootComponent
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    ...
```

---

## Documento novo, paramétrico, em mm

```python
doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
des = adsk.fusion.Design.cast(app.activeProduct)
des.designType = adsk.fusion.DesignTypes.ParametricDesignType
des.fusionUnitsManager.distanceDisplayUnits = \
    adsk.fusion.DistanceUnits.MillimeterDistanceUnits
root = des.rootComponent          # OBRIGATÓRIO: o root anterior é do design antigo

up = des.userParameters
up.add('camada', VI.createByString('0.12 mm'), 'mm', 'altura de camada')
up.add('base',   VI.createByString('17 * camada'), 'mm', '2,04 mm')
up.add('relevo', VI.createByString('7 * camada'),  'mm', '0,84 mm')
up.add('folga',  VI.createByString('0.2 mm'), 'mm', 'encaixe justo')
```

**Toda altura é `N * camada`.** É assim que a regra de 0,12 mm vira geometria:
quem pedir 0,8 mm recebe `7 * camada` = 0,84 mm, e isso vai na mensagem.
Ajuste depois é `up.itemByName('relevo').expression = '9 * camada'`.

---

## Sketch e extrusão

```python
sk = root.sketches.add(root.xYConstructionPlane)
sk.sketchCurves.sketchLines.addCenterPointRectangle(P(0,0,0), P(3,1.5,0))  # 60×30
sk.sketchCurves.sketchCircles.addByCenterRadius(P(-2.3,0,0), 0.35)          # furo Ø7
# o perfil com furo é o de maior área
prof = max((sk.profiles.item(i) for i in range(sk.profiles.count)),
           key=lambda p: p.areaProperties().area)
ext = root.features.extrudeFeatures
e1 = ext.addSimple(prof, VI.createByString('base'),
                   adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
b1 = e1.bodies.item(0); b1.name = 'slot1_base'
```

**Camada de cor por cima da base:** plano deslocado pelo parâmetro, sketch
nele, extrusão como **corpo novo** (cor diferente = corpo diferente; nunca
`Join` entre cores).

```python
pi = root.constructionPlanes.createInput()
pi.setByOffset(root.xYConstructionPlane, VI.createByString('base'))
plano = root.constructionPlanes.add(pi)
sk2 = root.sketches.add(plano)
sk2.sketchCurves.sketchCircles.addByCenterRadius(P(2.35,0,0), 0.4)  # Ø8, x 19,5..27,5 mm
e2 = ext.addSimple(sk2.profiles.item(0), VI.createByString('relevo'),
                   adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
e2.bodies.item(0).name = 'slot2_detalhe'
```

Gravado (rebaixo) na mesma cor: `CutFeatureOperation` com distância negativa.
Gravado com outra cor no fundo: corte na base **e** corpo novo da outra cor
preenchendo o rebaixo — dois corpos encostados, sem sobrepor.

**Cor embutida rente (inlay):** a segunda cor no rebaixo, com o topo na mesma altura da
base. Superfície lisa: não junta sujeira, não gasta, o copo apoia. `kit.embutir()` faz
numa linha, com o sketch no plano do topo da base (o mesmo do relevo):

```python
sk2 = root.sketches.add(kit.plano_em(root, 'base'))
texto = kit.texto_que_cabe(sk2, 'Felipe', area, 'Arial Black')
letras = kit.embutir(b1, texto['texto'], 4)     # 4 x camada = 0,48 mm, de 3 a 5
for i in range(letras.bodies.count):
    letras.bodies.item(i).name = f'slot2_texto_{i+1}'
```

Por dentro: extrusão `NewBody` do perfil para baixo, `-embutido` (User Parameter
`N * camada`, criado na primeira chamada), e `combineFeatures` em `Cut` da base com
esses corpos, `isKeepToolBodies = True`. Os dois encostam face a face, sem sobrepor: a
validação 1c dá `interferencias: []`. Ordem: depois de `chanfro_base` e de
`acabamento_topo`; o kit compara o volume cortado da base com o do corpo novo e para com
erro se o perfil passar da parte plana do topo (em cima da curva do fillet). Devolve a
`ExtrudeFeature`: nomeie e colora `feature.bodies`, como no relevo. Profundidade de 3 a 5
camadas (`kit.profundidade_embutido()` recusa o resto e piso de menos de 5 camadas). As
camadas do embutido têm duas cores, com troca por região em cada uma; o relevo troca uma
vez só, acima da base.

**Face na mesa** (F2): a face decorada impressa na placa texturizada, com o fosco da
placa e a cor nas primeiras camadas. Modele como sempre, com a cor embutida, e vire no
fim:

```python
estilo = kit.estilo_da_face(ESTILO_COR, FACE_NA_MESA)        # na mesa, sempre 'embutido'
kit.chanfro_base(b1, 0.5, 3.0, FACE_NA_MESA, MARGEM)          # chanfro no TOPO, que vai à mesa
kit.acabamento_topo(b1, 'fillet', 0.8, MARGEM, 3.0, FACE_NA_MESA)   # fillet EMBAIXO, que vira topo
letras = kit.embutir(b1, texto['texto'], 4)
# ... nomear e colorir ...
kit.face_na_mesa(root)       # gira 180° em Y e sobe 'base': cor de 0 a 4 x camada
aviso = kit.aviso_face_na_mesa(FACE_NA_MESA, FONTE, texto['altura_mm'])   # traço < 1 mm
```

Por dentro: duas features Move (`moveFeatures.createInput2`), `defineAsRotate` de 180° no
`yConstructionAxis` e `defineAsTranslateXYZ` com a expressão `base`, então mudar `base`
no Fusion acompanha; Fusion sem `createInput2` cai numa matriz fixa. Girar em Y é o mesmo
que espelhar em XY e em YZ (`mirrorFeatures` duas vezes), e dispensa
`sketchText.isHorizontalFlip`: visto de cima o texto sai espelhado, e lê certo para quem
tira a peça da mesa e a vira. Com Y para cima, a vista `back` mostra essa face. Relevo não
serve: a cor viraria a primeira camada e a base, por cima, ficaria no ar. A validação 1c
aceita o slot da cor começando em z = 0: não sugere "subir" corpo que nasce no mesmo z do
outro, e não conta como aresta viva a borda entre a cor e o rebaixo da base (fica dentro
da caixa de outro corpo na mesa).

---

## Texto

```python
sk = root.sketches.add(plano)
ti = sk.sketchTexts.createInput2('AMIGOS', 0.6)          # altura 6 mm
ti.setAsMultiLine(P(-1.5,-0.5,0), P(1.5,0.5,0),      # centrado em x = 0
                  adsk.core.HorizontalAlignments.CenterHorizontalAlignment,
                  adsk.core.VerticalAlignments.MiddleVerticalAlignment, 0)
ti.fontName = 'Arial'
txt = sk.sketchTexts.add(ti)
e = ext.addSimple(txt, VI.createByString('relevo'),
                  adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
for i in range(e.bodies.count):
    e.bodies.item(i).name = f'slot3_texto_{i+1}'
```

**Pegadinha testada:** a caixa do `setAsMultiLine` **não limita a largura** —
o texto transborda dela. Seis letras a 6 mm em Arial medem ~32 mm (≈ 5,4 mm por
letra). Depois de extrudar, leia a bounding box das letras e confirme que não
invadem furo nem outra cor; a validação 1c pega a sobreposição, mas é melhor
dimensionar antes. Meça também a **altura**: acento e descendente (Á, Ç, g, p)
passam da altura nominal da fonte. `kit.texto_que_cabe()` de `helpers/fusion_kit.py`
faz as duas medidas e centra pela bounding box real.

**Outra pegadinha testada:** texto extrudado vira **um corpo por letra** (AMIGOS →
6 corpos, fora da ordem de leitura), e `Combine/Join` de corpos que não se tocam não une — o Fusion
devolve os corpos separados de novo. Não brigue com isso: nomeie todos com o
mesmo `slotN_` e o `agrupar_3mf.py` junta no passo 3.

Texto pequeno: altura ≥ 6 mm em relevo, ≥ 8 mm gravado; traço ≥ 0,8 mm (≥ 1 mm com a
face na mesa, `kit.aviso_face_na_mesa()`: na primeira camada, linha fina descola).
Fonte com serifa fina some — prefira Arial, Arial Black, Verdana.
Fontes testadas por uso em `kit.FONTES_ESTILO` (traço medido em `TRACO_FONTE`);
nome de fonte inexistente dá erro `invalid input font name` (o Fusion não troca
sozinho). Negrito: `ti.textStyle = adsk.fusion.TextStyles.TextStyleBold`. Espaço entre
letras: `ti.definition.characterSpacing = 10` (em %, depois do `setAsMultiLine` ou do
`setAsAlongPath`). Contraste e contorno do texto: `modelos/README.md`.

---

## Revolução (vaso, pote, cúpula, anel)

```python
sk = root.sketches.add(root.xZConstructionPlane)
L = sk.sketchCurves.sketchLines
# perfil da PAREDE, fechado; aqui raio 15→20 mm, altura 30 mm, parede 1,2, piso 1,2
pts = [(0,0),(1.5,0),(2.0,-3.0),(1.88,-3.0),(1.38,-0.12),(0,-0.12)]
for a, b in zip(pts, pts[1:] + pts[:1]):
    L.addByTwoPoints(P(a[0],a[1],0), P(b[0],b[1],0))
eixo = L.addByTwoPoints(P(0,0,0), P(0,-3,0)); eixo.isConstruction = True
rv = root.features.revolveFeatures
ri = rv.createInput(sk.profiles.item(0), eixo,
                    adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
ri.setAngleExtent(False, VI.createByString('360 deg'))
corpo = rv.add(ri).bodies.item(0); corpo.name = 'slot1_vaso'
```

**Pegadinha testada:** no plano XZ, o **Y do sketch é o −Z do mundo**. Por isso
as alturas do perfil acima são negativas: y = −3 cm vira z = +30 mm. Confira
com a bounding box (z de 0 a 30) depois de criar.

Parede inclinada mais de 45° da vertical pede suporte — feche o perfil dentro
disso. Ângulo parcial (`'90 deg'`) faz cotovelo e setor.

Alternativa mais curta para pote/copo: extrusão do contorno + `shellFeatures`
removendo a face de cima, espessura `'1.2 mm'`.

---

## Acabamento: fillet e chamfer

```python
# arestas verticais da placa (b1, do exemplo de extrusão) — em corpo de
# revolução não há aresta reta vertical: escolha as arestas de outro jeito
arestas = adsk.core.ObjectCollection.create()
for ed in b1.edges:
    s, t = ed.startVertex.geometry, ed.endVertex.geometry
    # vertical = mesmo x e y, z diferente; sem o z, a borda circular do furo
    # (início == fim) entra junto e o fillet falha
    if abs(s.x-t.x) < 1e-6 and abs(s.y-t.y) < 1e-6 and abs(s.z-t.z) > 1e-6:
        arestas.add(ed)
# fillet ANTES das camadas de cor: depois, o relevo pode ficar para fora da borda
fi = root.features.filletFeatures.createInput()
fi.edgeSetInputs.addConstantRadiusEdgeSet(arestas, VI.createByString('3 mm'), True)
root.features.filletFeatures.add(fi)
```

Chanfro de 0,5–1 mm na aresta de **baixo** tira o pé de elefante (a primeira
camada esmagada que sai mais larga) e reduz empenamento (`fdm-a1.md`). Os modelos
chamam `kit.chanfro_base(corpo, CHANFRO_BASE)`: arestas com z = 0 (contorno e furos),
`chamferFeatures.createInput2()` + `addEqualDistanceChamferEdgeSet`. Ordem: depois do
fillet vertical e do shell, antes das camadas de cor. A validação 1c avisa aresta de
baixo sem chanfro.

Aresta de **cima** viva corta a mão, lasca e marca as camadas. Os modelos chamam
`kit.acabamento_topo(corpo, ACABAMENTO_TOPO, ACABAMENTO_MM, margem, espessura)`:
fillet (0,5–1 mm) ou chanfro (0,4–0,6 mm) nas arestas do plano mais alto do corpo
(z máximo: contorno, furo, rasgo, boca da caixa), ou `'nenhum'`. Ordem: depois do
fillet vertical, do shell e do `chanfro_base`, **antes** do relevo. O raio precisa
ser menor que a margem até o relevo (`RECUO`, `MARGEM`): o fillet ocupa essa faixa,
e o relevo em cima dela fica pendurado sobre a curva. `kit.checar_acabamento()`
para com erro antes de criar a feature, e também se o acabamento comer metade da
espessura (placa, parede).
Rosca de verdade: `threadFeatures` (o parafuso ainda pede folga de 0,3 mm).

---

## Cor: uma appearance por corpo

```python
lib = app.materialLibraries.itemByName('Fusion Appearance Library')
modelo = lib.appearances.itemByName('Paint - Enamel Glossy (Yellow)')

def colorir(body, hexcor):
    nome = 'cor_' + hexcor.lower()                       # ex.: cor_#e8b647
    a = des.appearances.itemByName(nome)
    if not a:
        a = des.appearances.addByCopy(modelo, nome)
        r, g, b = (int(hexcor[i:i+2], 16) for i in (1, 3, 5))
        for p in a.appearanceProperties:
            if isinstance(p, adsk.core.ColorProperty) and \
               p.id in ('opaque_albedo', 'generic_diffuse'):
                p.value = adsk.core.Color.create(r, g, b, 255)
    body.appearance = a
```

Os modelos de `modelos/` não colam esta função: chamam `kit.colorir(body, hexcor)`
de `helpers/fusion_kit.py`, que é a mesma receita. Script escrito do zero pode
importar o kit do mesmo jeito (`sys.path.insert` + `importlib.reload`, como no
passo 3) ou colar o trecho acima.

Testado: o 3MF exportado sai com a cor exata (`#E8B647FF`). Corpo sem
appearance sai no cinza padrão `#A0A0A0` — o `agrupar_3mf` avisa. Todos os
corpos de um mesmo `slotN` levam a mesma cor.

---

## Validação (passo 1c) — script readOnly

Antes de rodar, ponha em `LIMITE_MM` e `SLOTS` os valores de `maquina` em
`python scripts/config.py mostrar`. `CURVA = True` só para topo de forma curva, como
vaso com borda arredondada: altura fora de camada vira aviso, e isso vai na mensagem.

```python
import adsk.core, adsk.fusion, json, re

LIMITE_MM = 250
SLOTS = 4
CURVA = False
RE_SLOT = r'^slot(0|[1-9]\d*)_.+$'
RE_COR = r'^(?:cor|bubble)_(#[0-9a-f]{6})$'
# apoio e base: os mesmos limites de helpers/agrupar_3mf.py (o teste cobra)
APOIO_AVISO = 0.95
APOIO_ERRO = 0.5
BASE_MIN_MM = 15.0

def run(context):
    app = adsk.core.Application.get()
    des = adsk.fusion.Design.cast(app.activeProduct)
    root = des.rootComponent
    erros, avisos, out, cores = [], [], {}, {}
    parametro = des.userParameters.itemByName('camada')
    cam = parametro.value if parametro else None                # cm
    if cam is None:
        erros.append('parâmetro camada ausente')
    for comp in des.allComponents:
        if comp.id != root.id and comp.bRepBodies.count:
            erros.append(f'{comp.name}: corpo em subcomponente; mova para a raiz')
    corpos = list(root.bRepBodies)
    if not corpos:
        erros.append('design sem corpos')
    for b in corpos:
        bb = b.boundingBox
        z0, z1 = bb.minPoint.z, bb.maxPoint.z
        m = re.match(RE_SLOT, b.name)
        slot = int(m.group(1)) if m else 0
        cor = b.appearance.name if b.appearance else None
        c = re.match(RE_COR, cor or '')
        em_camadas = cam is not None and all(abs(v/cam - round(v/cam)) < 1e-3 for v in (z0, z1))
        if not 1 <= slot <= SLOTS:
            erros.append(f'{b.name}: nome fora do contrato slotN_descricao, N de 1 a {SLOTS}')
        if not b.isSolid:
            erros.append(f'{b.name}: corpo não sólido')
        if not c:
            erros.append(f'{b.name}: cor {cor} fora do padrão cor_#rrggbb')
        elif slot:
            cores.setdefault(slot, set()).add(c.group(1))
        if cam is not None and not em_camadas:
            (avisos if CURVA else erros).append(f'{b.name}: altura fora de múltiplo da camada')
        out[b.name] = dict(
            vol_mm3=round(b.volume * 1000, 2),
            x=round((bb.maxPoint.x-bb.minPoint.x)*10, 2),
            y=round((bb.maxPoint.y-bb.minPoint.y)*10, 2),
            z=[round(z0*10, 3), round(z1*10, 3)],
            z_em_camadas=em_camadas, cor=cor)
        if abs(z0) < 1e-6:     # aresta na mesa entre o fundo e uma parede quase vertical
            # face na mesa (F2): a cor embutida também toca z = 0; a aresta entre ela e o
            # rebaixo da base fica dentro da caixa de outro corpo na mesa e não é borda
            na_mesa = [o.boundingBox for o in corpos
                       if o is not b and abs(o.boundingBox.minPoint.z) < 1e-6]
            vivas = 0
            for ed in b.edges:
                ebb = ed.boundingBox
                if abs(ebb.minPoint.z) > 1e-6 or abs(ebb.maxPoint.z) > 1e-6:
                    continue
                if any(all(getattr(o.minPoint, k) - 1e-6 <= getattr(ebb.minPoint, k)
                           and getattr(ebb.maxPoint, k) <= getattr(o.maxPoint, k) + 1e-6
                           for k in 'xy') for o in na_mesa):
                    continue
                for f in ed.faces:
                    ok, n = f.evaluator.getNormalAtPoint(f.pointOnFace)
                    if ok and abs(n.z) < 0.5:
                        vivas += 1
                        break
            if vivas:
                avisos.append(f'{b.name}: {vivas} aresta(s) de baixo sem chanfro (pé de elefante)')
    for slot, usadas in cores.items():
        if len(usadas) > 1:
            erros.append(f'slot{slot}: corpos com cores diferentes {sorted(usadas)}')
    # união das caixas dos CORPOS (root.boundingBox inclui sketches e planos)
    tudo, interf = [0, 0, 0], []
    if corpos:
        bbs = [b.boundingBox for b in corpos]
        mn = [min(getattr(c.minPoint, k) for c in bbs) for k in 'xyz']
        mx = [max(getattr(c.maxPoint, k) for c in bbs) for k in 'xyz']
        tudo = [round((a - b) * 10, 2) for a, b in zip(mx, mn)]
    if any(v > LIMITE_MM for v in tudo):
        erros.append(f'peça de {tudo} mm não cabe em {LIMITE_MM} mm')
    if len(corpos) > 1:
        colecao = adsk.core.ObjectCollection.create()
        for b in corpos: colecao.add(b)
        interf = [(r.entityOne.name, r.entityTwo.name,
                   round(r.interferenceBody.volume*1000, 3))
                  for r in des.analyzeInterference(des.createInterferenceInput(colecao))]
    if interf:
        erros.append(f'volumes sobrepostos: {interf}')
    # apoio: o fundo de cada corpo acima da mesa precisa estar sobre outro corpo. Uma
    # cópia temporária desce uma camada; a fatia dela entre z0 - camada e z0 - camada/2
    # (a primeira meia camada do corpo, já descida) cruza com os corpos de baixo:
    # volume ÷ (camada/2) = área apoiada. Não mexe no design.
    def fundo(b, z):   # faces planas viradas para baixo (normal -z) em z = z
        area, caixa = 0.0, None
        for f in b.faces:
            fb = f.boundingBox
            if abs(fb.minPoint.z - z) > 1e-5 or abs(fb.maxPoint.z - z) > 1e-5:
                continue
            ok, n = f.evaluator.getNormalAtPoint(f.pointOnFace)
            if ok and n.z < -0.999:
                area += f.area
                xy = [fb.minPoint.x, fb.minPoint.y, fb.maxPoint.x, fb.maxPoint.y]
                caixa = xy if caixa is None else [min(caixa[0], xy[0]), min(caixa[1], xy[1]),
                                                  max(caixa[2], xy[2]), max(caixa[3], xy[3])]
        return area, caixa
    apoio, mesa = {}, min((b.boundingBox.minPoint.z for b in corpos), default=0)
    tbm = adsk.fusion.TemporaryBRepManager.get() if cam else None
    for b in corpos if cam else []:
        bb = b.boundingBox
        z0 = bb.minPoint.z
        if z0 - mesa < cam / 2:
            apoio[b.name] = 100
            continue
        area, _ = fundo(b, z0)
        if area <= 0:
            continue
        fatia = tbm.copy(b)
        desce = adsk.core.Matrix3D.create()
        desce.translation = adsk.core.Vector3D.create(0, 0, -cam)
        tbm.transform(fatia, desce)
        lx, ly = bb.maxPoint.x - bb.minPoint.x + 0.2, bb.maxPoint.y - bb.minPoint.y + 0.2
        meio = adsk.core.Point3D.create((bb.minPoint.x + bb.maxPoint.x) / 2,
                                        (bb.minPoint.y + bb.maxPoint.y) / 2, z0 - 1.25 * cam)
        caixa = tbm.createBox(adsk.core.OrientedBoundingBox3D.create(
            meio, adsk.core.Vector3D.create(1, 0, 0), adsk.core.Vector3D.create(0, 1, 0),
            lx, ly, 1.5 * cam))
        inter = adsk.fusion.BooleanTypes.IntersectionBooleanType
        tbm.booleanOperation(fatia, caixa, inter)
        volume = 0.0
        for o in corpos:
            ob = o.boundingBox
            if o is b or ob.maxPoint.z <= z0 - cam + 1e-6 or ob.minPoint.z >= z0 - cam / 2                     or ob.maxPoint.x <= bb.minPoint.x + 1e-6 or bb.maxPoint.x <= ob.minPoint.x + 1e-6                     or ob.maxPoint.y <= bb.minPoint.y + 1e-6 or bb.maxPoint.y <= ob.minPoint.y + 1e-6:
                continue
            comum = tbm.copy(fatia)
            if tbm.booleanOperation(comum, tbm.copy(o), inter):
                volume += comum.volume
        fracao = min(1.0, volume / (cam / 2) / area)
        apoio[b.name] = round(100 * fracao)
        if fracao < APOIO_AVISO:
            (erros if fracao < APOIO_ERRO else avisos).append(
                f'{b.name}: {100 * (1 - fracao):.0f}% do fundo sem apoio a '
                f'{(z0 - mesa) * 10:.2f} mm da mesa — imprime no ar')
    # base: área que adere à mesa (faces de baixo em z mínimo, de todos os corpos; cor
    # embutida rente à mesa, F2, soma junto com a base)
    base_area, base_caixa = 0.0, None
    for b in corpos:
        if abs(b.boundingBox.minPoint.z - mesa) < 1e-6:
            area, cx = fundo(b, mesa)
            base_area += area
            if cx:
                base_caixa = cx if base_caixa is None else [
                    min(base_caixa[0], cx[0]), min(base_caixa[1], cx[1]),
                    max(base_caixa[2], cx[2]), max(base_caixa[3], cx[3])]
    lados = [round((base_caixa[2] - base_caixa[0]) * 10, 2),
             round((base_caixa[3] - base_caixa[1]) * 10, 2)] if base_caixa else [0.0, 0.0]
    base = dict(area_mm2=round(base_area * 100, 2), lados_mm=lados)
    if corpos and min(lados) <= 0:
        avisos.append('a peça toca a mesa só num ponto ou numa aresta — descola; aplaine a '
                      'base (no Blender, aplainar_base) ou apoie num disco')
    elif corpos and min(lados) < BASE_MIN_MM:
        avisos.append(f'base de {lados[0]:.0f} × {lados[1]:.0f} mm ({base["area_mm2"]:.0f} mm²)'
                      ' — use brim')
    # peças separadas de slots diferentes na mesma altura: troca de cor por região
    # em cada camada comum, a troca mais cara (fdm-a1.md)
    def slot_de(b):
        m = re.match(RE_SLOT, b.name)
        return int(m.group(1)) if m else 0
    trocas, subir = {}, {}
    for i, a in enumerate(corpos if cam else []):
        for b in corpos[i + 1:]:
            sa, sb = slot_de(a), slot_de(b)
            if not sa or not sb or sa == sb:
                continue
            A, B = a.boundingBox, b.boundingBox
            separados = (A.maxPoint.x < B.minPoint.x - 1e-3 or B.maxPoint.x < A.minPoint.x - 1e-3
                         or A.maxPoint.y < B.minPoint.y - 1e-3 or B.maxPoint.y < A.minPoint.y - 1e-3)
            comum = min(A.maxPoint.z, B.maxPoint.z) - max(A.minPoint.z, B.minPoint.z)
            if separados and comum > cam / 2:
                par = f'slot{min(sa, sb)} x slot{max(sa, sb)}'
                trocas[par] = max(trocas.get(par, 0), round(comum / cam))
            # corpo que começa DENTRO da altura do outro (acima do pé dele) e passa do
            # topo: dá para subir. Os dois a partir do mesmo z (face na mesa) não: subir
            # deixaria o corpo no ar onde o outro não está embaixo
            for (s1, C), (s2, D) in (((sa, A), (sb, B)), ((sb, B), (sa, A))):
                if not separados and D.minPoint.z + cam / 2 <= C.minPoint.z < D.maxPoint.z - cam / 2 \
                        and C.maxPoint.z > D.maxPoint.z + cam / 2:
                    n = round((D.maxPoint.z - C.minPoint.z) / cam)
                    subir[(s1, s2)] = max(subir.get((s1, s2), (0, 0)),
                                          (n, round(D.maxPoint.z * 10, 3)))
    for par, n in sorted(trocas.items()):
        avisos.append(f'troca por região em {n} camadas ({par}): peças separadas na mesma '
                      'altura; mesma cor ou duas placas economizam purga')
    # bandas de cor: um corpo sólido ocupa toda a altura da própria caixa, então a
    # união das faixas de z de cada slot diz que cores cada camada tem. Camada com
    # mais de uma cor troca por região (cara); mudar de cor entre camadas é uma troca só.
    faixas, por_camada, sugestoes = {}, [], []
    for b in corpos if cam else []:
        if slot_de(b):
            faixas.setdefault(slot_de(b), []).append([b.boundingBox.minPoint.z,
                                                      b.boundingBox.maxPoint.z])
    for s, lista in faixas.items():
        juntas = []
        for z0, z1 in sorted(lista):
            if juntas and z0 <= juntas[-1][1] + 1e-6:
                juntas[-1][1] = max(juntas[-1][1], z1)
            else:
                juntas.append([z0, z1])
        faixas[s] = juntas
    if faixas:
        z_base = min(f[0][0] for f in faixas.values())
        n_cam = round((max(f[-1][1] for f in faixas.values()) - z_base) / cam)
        por_camada = [{s for s, fx in faixas.items()
                       if any(z0 < z_base + (k + 0.5) * cam < z1 for z0, z1 in fx)}
                      for k in range(n_cam)]
    multicor = sum(len(c) > 1 for c in por_camada)
    custo = {None: 0}    # menor nº de trocas terminando em cada cor; a camada começa
    for cs in por_camada:    # pela cor em que a anterior terminou
        if cs:
            custo = {e: min(t + len(cs) - (c is None or c in cs) + (e == c and len(cs) > 1)
                            for c, t in custo.items())
                     for e in cs}
    trocas_est = min(custo.values())
    if multicor:
        avisos.append(f'{multicor} de {len(por_camada)} camadas com mais de uma cor '
                      f'(~{trocas_est} trocas de filamento): troca por região é a cara')
    for (s1, s2), (n, topo) in sorted(subir.items()):
        sugestoes.append(f'slot{s1} começa {n} camada(s) abaixo do topo do slot{s2}: '
                         f'comece em z = {topo} mm (por cima) e corte essas trocas')
    por_cor = {}
    for s, usadas in cores.items():
        if len(usadas) == 1:
            por_cor.setdefault(next(iter(usadas)), []).append(s)
    for cor, ss in sorted(por_cor.items()):
        if len(ss) > 1:
            sugestoes.append(f'{", ".join(f"slot{s}" for s in sorted(ss))} com a mesma cor '
                             f'{cor}: junte num slot só')
    if multicor > max(trocas.values(), default=0) and not subir:
        sugestoes.append('menos trocas: cada cor numa faixa de z própria, começando onde a '
                         'anterior termina (quadro/brasão em camadas, relevo por cima)')
    print(json.dumps(dict(ok=not erros, erros=erros, avisos=avisos, corpos=out,
                          total_mm=tudo, n_slots=len(cores), interferencias=interf,
                          apoio=apoio, base=base,
                          trocas_por_regiao=trocas, camadas=len(por_camada),
                          camadas_multicor=multicor, trocas_estimadas=trocas_est,
                          faixas_z={f'slot{s}': [[round(z0 * 10, 3), round(z1 * 10, 3)]
                                                 for z0, z1 in fx]
                                    for s, fx in sorted(faixas.items())},
                          sugestoes=sugestoes),
                     ensure_ascii=False))
```

Precisa dar `ok: true`. A lista `erros` diz o que corrigir, e `avisos` vai na mensagem.
Corpo sem cor atribuída aparece como `Steel - Satin`, o padrão do Fusion, e cai em
`erros`. Faces encostadas (camada de cor sobre a base) **não** contam como
interferência; volume sobreposto conta, e é defeito: cor misturada na mesma região.
Peças que não se tocam, de slots diferentes, na mesma faixa de altura (caixa e tampa
lado a lado em duas cores) viram aviso `troca por região em N camadas`: diga o custo
no 1e e sugira a mesma cor ou duas placas.

Apoio: corpo que começa acima da mesa precisa estar **sobre outro corpo**. O script
copia cada um (`TemporaryBRepManager`, nada entra no design), desce a cópia uma camada,
corta a primeira meia camada dela e cruza com os corpos de baixo: volume ÷ meia camada é
a área apoiada, comparada com as faces planas de baixo (normal −Z) do corpo. `apoio`
traz o % por corpo (100 para quem está na mesa). Abaixo de 95% vira aviso
`slot2_texto_3: N% do fundo sem apoio a 3.00 mm da mesa — imprime no ar`; abaixo de 50%,
erro: letra que passou da borda, relevo deslocado depois de mudar parâmetro. Limites e
texto são os de `helpers/agrupar_3mf.py` (`APOIO_AVISO`, `APOIO_ERRO`), que o
`scripts/validar.py` usa no 3MF; o teste cobra que são iguais.

Base: `base` traz a área das faces de baixo no z mínimo, somando todos os corpos
(`area_mm2`) e a caixa dela (`lados_mm`). Lado menor que 15 mm (`BASE_MIN_MM`) vira
aviso `base de X × Y mm (N mm²) — use brim`; peça que toca a mesa num ponto ou numa
aresta também. Cor embutida rente à mesa (face na mesa, F2) soma com a base e não
gera aviso.

Bandas de cor: `faixas_z` traz, por slot, as faixas de altura em mm (corpos do mesmo
slot que se emendam viram uma faixa só); `camadas_multicor` conta as camadas com mais
de uma cor, encostadas ou não; `trocas_estimadas` é o menor número de trocas de
filamento que essas faixas permitem, contando também a troca entre faixas. Vem da
caixa de cada corpo: sólido conexo ocupa toda a altura da própria caixa. Com camada
multicor, um aviso dá o total, e `sugestoes` traz o rearranjo que cabe: subir o slot
que começa abaixo do topo de outro, juntar slots da mesma cor, ou cada cor na sua
faixa de z. Cor embutida rente (F1) não recebe "subir": as camadas multicor dela são
o preço do acabamento.

---

## Screenshot

`fusion_mcp_read` com `queryType: "screenshot"`, `direction` em
`iso-top-right`, `front`, `top` e o fundo (abaixo),
`width: 800, height: 500`. Antes, enquadre: `app.activeViewport.fit()` no fim
do script de modelagem.

**Pegadinha testada:** com o Fusion em **Y para cima** (o padrão de muitas
instalações), a vista `top` mostra a peça de lado e quem mostra o topo é `front`.
Se `top` vier com a peça fina como uma linha, use `front`.

**Fundo:** com Y para cima, quem mostra a face de baixo é `back` (e `bottom` mostra
de lado). Todo modelo tem chanfro de base, então a vista do fundo entra sempre.

### Zoom no detalhe e corte

As três vistas mostram a peça inteira e escondem o que mais estraga a peça: letra
encostada na borda, perna de letra sumindo, parede e piso da caixa. Duas receitas
do kit (`helpers/fusion_kit.py`) põem a câmera onde importa. A câmera usa as
coordenadas do **modelo** (z = altura), então não depende de Y ou Z para cima. Depois
de cada uma, screenshot com **`direction: "current"`**, 800×500.

```python
import adsk.core, adsk.fusion, importlib, sys

HELPERS = r'<pasta da skill>/helpers'

def run(context):
    if HELPERS not in sys.path:
        sys.path.insert(0, HELPERS)
    import fusion_kit as kit
    importlib.reload(kit)
    root = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct).rootComponent
    # zoom: caixa dos corpos com esse prefixo, vista 'cima', 'baixo', 'frente', 'lado'
    # ou 'iso' (ou um vetor), 20% de respiro; texto lê em pé na imagem
    print(kit.zoom_no_detalhe(root, 'slot2_texto', 'cima'))
    # corte de peça oca, no lugar do zoom: section analysis no meio, fora da timeline
    # kit.vista_em_corte(root, 'slot1_caixa', 'x')
```

- **Zoom:** o prefixo escolhe o detalhe: `slot2_texto` (o texto), o slot do menor
  detalhe, ou `''` com `'baixo'` para o fundo inteiro. Devolve a caixa em mm.
- **Corte** (caixa, vaso, organizador): `vista_em_corte(root, prefixo, eixo)` corta
  ao meio, perpendicular a `'x'` ou `'y'`, e enquadra a metade que fica, de frente
  para o corte. A hachura mostra parede, piso e aba. A análise não é geometria, mas
  **apague depois do screenshot**, num script curto com
  `kit.vista_em_corte_fim(root)`: remove toda section analysis e roda `fit()`. O
  documento termina como estava (mesma timeline, mesmos corpos).
- **Volta ao todo:** vista com nome (`front`, `back`) gira a câmera mas **mantém o
  zoom**. Rode `app.activeViewport.fit()` antes de usá-la.

---

## Salvar no projeto do Fusion

O nome vem de `fusion.projeto`, em `python scripts/config.py mostrar`.

```python
PROJETO = '<fusion.projeto>'
dp = app.data.dataProjects
proj = next((dp.item(i) for i in range(dp.count)
             if dp.item(i).name == PROJETO), None)
if proj is None:
    proj = dp.add(PROJETO)
app.activeDocument.saveAs('Porta-copo Girassol', proj.rootFolder,
                          'generate-bambu', '')
```

Na primeira peça o projeto ainda não existe, e o código cria. O salvamento sobe
para a nuvem em segundo plano. Nas voltas de ajuste: `app.activeDocument.save('ajuste: …')`
gera versão nova do mesmo documento.

Se `saveAs` falhar (sem rede, hub offline), siga sem salvar e diga isso numa
linha — o 3MF não depende do documento salvo.

---

## Exportar o 3MF (passo 3)

O script só exporta o bruto. Agrupar é outro passo, em terminal, para não colar o
helper a cada peça:

```python
import adsk.core, adsk.fusion, os

def run(context):
    app = adsk.core.Application.get()
    des = adsk.fusion.Design.cast(app.activeProduct)
    root = des.rootComponent
    pasta = r'<pasta_saida>'                     # do diagnostico.py
    os.makedirs(pasta, exist_ok=True)
    bruto = os.path.join(pasta, '.porta-copo-girassol.bruto.3mf')
    opt = des.exportManager.createC3MFExportOptions(root, bruto)
    opt.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementHigh
    des.exportManager.execute(opt)
    print(bruto)
```

```
python scripts/agrupar.py "<pasta_saida>/.porta-copo-girassol.bruto.3mf" "<pasta_saida>/porta-copo-girassol.3mf" --apagar-bruto
```

O bruto fica em `pasta_saida`, e não em temp, porque o terminal de alguns agentes roda
em sandbox e não lê a pasta temporária do Fusion.

**Sem terminal:** o próprio script agrupa, importando o helper pela pasta da skill. O
`reload` é obrigatório: o Python do Fusion continua vivo depois que o plugin atualiza.

```python
import adsk.core, adsk.fusion, importlib, json, os, sys

def run(context):
    app = adsk.core.Application.get()
    des = adsk.fusion.Design.cast(app.activeProduct)
    root = des.rootComponent
    sys.path.insert(0, r'<pasta da skill>/helpers')
    import agrupar_3mf
    importlib.reload(agrupar_3mf)
    final = r'<pasta_saida>/porta-copo-girassol.3mf'
    bruto = final + '.bruto.3mf'
    os.makedirs(os.path.dirname(final), exist_ok=True)
    opt = des.exportManager.createC3MFExportOptions(root, bruto)
    opt.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementHigh
    des.exportManager.execute(opt)
    rel = agrupar_3mf.agrupar_por_slot(bruto, final)
    os.remove(bruto)
    print(json.dumps(rel, ensure_ascii=False))
```

**Último recurso:** se o `import` falhar, cole `helpers/agrupar_3mf.py` inteiro no
começo do script e chame `agrupar_por_slot()` direto.

Testado: o Fusion exporta um `<object>` por corpo, nomeado, em `millimeter`, com a cor;
o agrupamento devolve um objeto por slot com malhas fechadas e volume igual ao do B-rep
(diferença < 0,1 %).

**Cor no Bambu Studio — testado:** o 3MF bruto do Fusion põe a cor só no
objeto, e o Bambu Studio **ignora** essa forma (cria filamentos com cores
padrão e deixa tudo no filamento 1). Por isso o `agrupar_3mf` grava a cor
também por triângulo (`colorgroup` + `pid/p1`): aí o Bambu Studio abre o
diálogo *Standard 3mf Import color* com as cores certas. Nunca mande o 3MF
bruto do Fusion para o slicer.

`MeshRefinementHigh` dá desvio de ~0,014 mm (um furo de Ø20 sai com ~190
lados) — abaixo do que a A1 resolve, então **não há compensação de polígono
inscrito a fazer**. Não use `isOneFilePerBody` nem `sendToPrintUtility`: o
arquivo é um só e quem abre o Bambu Studio é o passo 5.

---

## Fechar e desfazer

- Desfazer o último script: `fusion_mcp_update` `{featureType: "undo"}`.
- Documento de teste: `app.activeDocument.close(False)` (descarta).
- Documentos abertos: `fusion_mcp_read` `{queryType: "document", operation: "open"}`.

---

## Encaixes prontos: ímã, porca, inserto, escareado, pendurador, pino

`helpers/fusion_kit.py` faz cada encaixe numa linha, cortando (ou somando, no pino) só
o corpo dado, com x e y em mm. As medidas saem de funções puras testadas
(`medidas_ima`, `medidas_porca`, `medidas_escareado`, `medidas_pendurador`,
`medidas_pino`), com as folgas de `fdm-a1.md` e toda altura em camadas inteiras. Cada
função devolve um dict com as medidas: ponha no resumo JSON e, no ímã embutido, a
`mensagem` com a camada da pausa vai no 1e. Peça fina demais dá `ValueError`, com a
espessura que falta: sempre sobram 5 camadas (0,6 mm) de piso ou teto.

**Ordem:** base → fillet vertical → encaixes → `chanfro_base` → camadas de cor. Com os
encaixes antes do chanfro, a borda dos furos abertos na mesa também é chanfrada, e o pé
de elefante não estreita o furo.

```python
kit.bolsao_ima(placa, -35, 20, '6x3', 'embutido')    # fechado; devolve pausa_camada
kit.bolsao_ima(placa, -35, -20, '8x2', 'fundo')      # aberto na mesa; cola depois
kit.inserto_porca(placa, -10, 20, 'M3')              # sextavado embaixo + passante
kit.inserto_porca(bloco, 100, -10, 'M3', 'quente')   # furo do inserto, aberto em cima
kit.furo_escareado(placa, -10, -20, 4.0)             # parafuso de 4 mm, cabeça rente
kit.pendurador(placa, 15, -25)                       # fechadura atrás; corre para +y
kit.pino_alinhamento(placa, 35, 20, 6.0)             # pino em D sobe do topo
kit.pino_alinhamento(bloco, 80, 0, 6.0, furo=True)   # furo em D, aberto embaixo
```

| Encaixe | Medida (padrão) | Folga | Profundidade | Peça mínima |
|---|---|---|---|---|
| Ímã 6×3 | Ø6,3 | 0,15 por lado | 26 camadas (3,12) | 3,72 aberto · 4,32 embutido |
| Ímã 8×2 | Ø8,3 | 0,15 por lado | 18 camadas (2,16) | 2,76 aberto · 3,36 embutido |
| Ímã 10×3 | Ø10,3 | 0,15 por lado | 26 camadas (3,12) | 3,72 aberto · 4,32 embutido |
| Porca M3 / M4 | sextavado 5,8 / 7,3 entre faces; passante Ø3,6 / Ø4,6 | 0,15 por lado | 22 / 28 camadas | 3,24 / 3,96 |
| Inserto a quente M3 / M4 | Ø4,0 / Ø5,6 | nenhuma (o aperto segura) | inserto + 1 mm: 56 / 76 camadas | 7,32 / 9,72 |
| Escareado (parafuso 4) | furo Ø4,6, cabeça Ø8,4 a 90° | 0,2 por lado + 0,2 no furo | chanfro de 1,9 | 2,52 |
| Pendurador (parafuso 4, cabeça 8 × 2,8) | fenda 4,8, entrada e canal 8,8, curso 8,8 | 0,4 por lado | aba 10 + canal 27 camadas | 5,04 |
| Pino em D Ø6 | face plana a 2,1 do centro; furo Ø6,4, plana a 2,3 | 0,2 por lado | pino 75 camadas (1,5 × Ø), furo 76 | furo: 9,72 |

Medidas em mm. O inserto a quente segue o tamanho comum (M3 × 5,7 e M4 × 8,1); outro
inserto, mude `INSERTOS_QUENTE`. Folga medida na placa de calibração: passe `folga=`.

**Pausa do ímã embutido.** A primeira camada tem 2 × camada (0,24 mm), como o
`scripts/perfis.py` grava no projeto; as outras, 0,12. A camada k começa em
`0,24 + (k − 2) × 0,12`, e `kit.camada_da_pausa(z)` faz a conta. Exemplo: placa de 4,8 mm
com ímã 6×3 embutido, bolsão de 0,6 a 3,72 mm, **pausa na camada 31**, que começa em
3,72 mm (a régua do Bambu Studio mostra o topo dela, 3,84). Na pausa, os ímãs entram todos
com o mesmo polo para cima. Quem põe a pausa é o usuário, no Bambu Studio: a skill só diz
a camada.

**Pendurador:** a placa imprime de face para cima, então o fundo é as costas. A cabeça do
parafuso entra pelo círculo e a placa desce: o parafuso corre para +y (o topo da placa)
e a aba de 1,2 mm segura a cabeça. O teto do canal é uma ponte de 8,8 mm, que a A1 faz
sem suporte.

**Pino em D:** a face plana faz o pino só entrar de um jeito, o que tira os quatro jeitos
errados de montar (`fdm-a1.md`). Pino e furo vão nas mesmas (x, y), com o mesmo `chato`,
e a peça do furo na posição de uso. Se ela imprimir virada (furo no `'topo'`), espelhe o
x e o `chato` em x.

**Fora por enquanto:** dobradiça print-in-place (folga de 0,3 a 0,4 mm) e snap-fit em
cantilever. Pedem geometria fora do plano XY e conferência na impressão real.

---

## Texturas de superfície: nervuras, canais, facetado, grade hexagonal, recartilhado

A peça deixa de ser chapa lisa com uma linha do `helpers/fusion_kit.py`. Cada textura tem
uma função pura que confere as medidas antes de tocar no Fusion (`medidas_nervuras`,
`perfil_nervura`, `secoes_facetado`, `medidas_grade_hex`, `medidas_recartilhado`) e uma
função do Fusion que mexe só no corpo dado.

**Fusion lento:** padrão com muita cópia trava o Fusion e deixa a malha do 3MF pesada.
Todo padrão passa por `kit.checar_instancias` (no máximo `INSTANCIAS_MAX = 96` cópias) e
usa `patternComputeOption` `'identico'`: cada cópia repete a primeira sem recalcular a
interseção. Use `'ajustar'` só se uma cópia terminar diferente da semente (borda irregular).

**Parede:** corte que entra na parede passa por `kit.parede_que_sobra` e nunca deixa menos
de 0,8 mm (`PAREDE_AVISO_MM`, o slicer apaga abaixo disso). Nervura em relevo e facetado
só somam plástico: a parede fica inteira (o facetado recua 0,1 mm para não encostar
tangente). A conta é na horizontal, como o slicer fatia; na perpendicular de parede
inclinada sai um pouco menos (canal de 0,8 em parede de 1,6 a 7,5°: 0,79 medido no
Fusion). Por isso o vaso usa `NERVURA_PROF = 0.6` por padrão, que deixa 1,0 mm.

Conferido no Fusion em 06/12/2026, com os parâmetros padrão: vaso liso 1,8 s, nervuras
2,4 s, canais 2,2 s, facetado 3,3 s; organizador com 180 furos e os cantos internos da
#63, 5,4 s; botão Ø30 recartilhado (48 V), 0,3 s. Todos `ok: true` na validação.

```python
# vaso: o trecho reto do corpo, do pé até uma parede abaixo da boca (raio, z em mm)
m = kit.medidas_nervuras(24, 2.0, 0.8, r_min, PAREDE, 'canal')    # recusa parede < 0,8
secao = kit.perfil_nervura(r0, z0, r1, z1, 0.8, 'canal')           # teto do canal a 45°
kit.nervuras(vaso, secao, 24, 2.0, 'canal')                        # extrusão + padrão
f = kit.secoes_facetado(r0, z0, r1, z1, 8, PAREDE)                 # saia e quina a 45°
kit.facetado(vaso, f['secoes'], 8, f['nucleo'])                    # lofts + combine
# fundo vazado: uma área por compartimento, por último (depois do acabamento)
kit.grade_hex(bandeja, centros, (larg, prof), parede, 6.0, 2.0)
# botão ou tampa cilíndrica: V de 90°, 0,6 mm, 48 cortes
kit.recartilhado(botao, 48, 0.6, 90.0, parede_mm=None)
```

| Textura | Como é feita | Regra que o kit cobra | Uso |
|---|---|---|---|
| Nervuras | seção no plano XZ, extrusão simétrica somada, `circularPatternFeatures` | largura e vão ≥ 0,8 mm; rampa de baixo a 45° (sem balanço) | `vaso.py`, `TEXTURA = 'nervuras'` |
| Canais | a mesma seção cortando a parede | parede atrás ≥ 0,8 mm; teto a 45° | `vaso.py`, `TEXTURA = 'canais'` |
| Facetado | lofts entre polígonos (saia, corpo, telhado), núcleo cônico cortado, `combineFeatures` na peça | 5 a 36 lados; quina ≤ 45° da vertical; face tangente à parede | `vaso.py`, `TEXTURA = 'facetado'` |
| Grade hexagonal | furo em colmeia (par de sementes A e B por área), `rectangularPatternFeatures` | barra e margem ≥ 0,8 mm; furo ≥ 1,6 mm | `organizador_gaveta.py`, `FUNDO_VAZADO = True` |
| Recartilhado | triângulo do V no plano da base, corte em toda a altura, padrão circular | boca do V ≥ 0,8 mm e ≤ passo; parede atrás ≥ 0,8 mm em peça oca | tampa ou botão cilíndrico |

**Ordem:** base → shell → `chanfro_base` → `acabamento_topo` → textura → relevo de cor.
Com a textura antes, o chanfro e o fillet percorrem centenas de arestas a mais: no
organizador com 180 furos, 34 s em vez de ~5 s. Por isso a borda dos furos da grade na
mesa fica sem chanfro, e a validação 1c avisa `N aresta(s) de baixo sem chanfro`: aviso
esperado, diga no 1e (o pé de elefante só estreita a primeira camada do furo).

**Pegadinhas:** a seção da nervura sai pelo `modelToSketchSpace` (no plano XZ o y do
sketch é o −z do mundo). No facetado, a capa é um corpo novo: sem o núcleo cortado ela
encheria o lado de dentro do vaso. No vaso, rode a validação com `CURVA = True` (a boca
arredondada).

Fora por enquanto: borda decorativa na placa (moldura dupla, canto recortado) e textura
na tampa da `caixa_tampa.py`.

---

## Vaso em spline, torção e modo vaso

Três opções do `modelos/vaso.py` (#68), todas desligadas por padrão, em cima do pé, da
boca e do dreno da #67 e das texturas acima.

**Spline** (`PERFIL = 'spline'`): `sketchFittedSplines.add` pelos `RAIOS`, em alturas
iguais do pé à boca (`kit.alturas_dos_raios`). A parede de dentro é a mesma spline com
cada ponto uma `PAREDE` para dentro (a spline do Fusion passa por pontos deslocados do
mesmo jeito, então a parede horizontal fica igual em toda a altura). O balanço é
conferido **em cada trecho da curva**, não só do pé à boca: antes do Fusion, na spline
natural do kit (`kit.spline_natural` + `kit.checar_balanco_curva`); depois, na curva que
o Fusion fez de verdade (`kit.amostrar_curva`, 200 pontos via `worldGeometry.evaluator`),
que não é idêntica à natural (RAIOS da issue: 27,5° na natural, 28,7° no Fusion, e a
barriga sai 0,2 mm mais larga). Sem pé, a spline começa 1 mm acima do piso, depois de
um trecho reto.

**Torção** (`TEXTURA = 'facetado'` + `TORCAO_GRAUS`): a mesma capa do facetado (F5), com
o polígono de `FACETAS` lados girado aos poucos. `kit.secoes_torcidas` generaliza
`kit.secoes_facetado` para perfil curvo e giro: com perfil reto e giro 0 dá as mesmas
seções (o vaso continua usando a do F5 nesse caso). Saia e telhado não giram e ficam
com a quina a 45°; o corpo gira por igual, uma seção a cada `PASSO_TORCAO` (3°) de giro
e a cada 4 mm de perfil curvo, no máximo `SECOES_MAX` (40). `kit.facetado` aceita a
seção `(z, apótema, giro°)` e faz o corpo num loft só por todas as seções do meio.
Balanço, conta conservadora: `|dr/dz| / cos(180°/lados) + ω · apótema · tan(180°/lados)`
(ω = giro por mm) até tan 45°. Hexágono gira menos que octógono no mesmo vaso: a face
larga empurra mais.

**Modo vaso** (`MODO_VASO = True`): o perfil revolvido fecha no eixo, maciço, sem
parede, piso, canto nem boca arredondada; o topo é plano em `N * camada`. Feito para o
*spiral vase mode*: o fatiador imprime só o contorno, uma linha, sem costura. Só vale
com 1 cor e pede `spiral_mode` no fatiador; o JSON do modelo traz
`modo_vaso.aviso` com isso, e o `fatiar.py` não muda. Dreno é recusado (viraria uma
parede a mais no espiral).

```python
zs = kit.alturas_dos_raios(len(RAIOS), z_corpo, z_boca)
kit.checar_balanco_curva(kit.spline_natural(RAIOS, zs), 'perfil em spline')
col = adsk.core.ObjectCollection.create()
for r, z in zip(RAIOS, zs):
    col.add(P(cm(r), cm(-z), 0))                 # plano XZ: y do sketch = -z
curva = sk.sketchCurves.sketchFittedSplines.add(col)
# ... revolve ...
amostras = kit.amostrar_curva(curva, 200)          # a spline que o Fusion fez
kit.checar_balanco_curva(amostras, 'perfil em spline no Fusion')
f = kit.secoes_torcidas(amostras_da_capa, 8, PAREDE, 45.0)
kit.facetado(vaso, f['secoes'], 8, f['nucleo'])
```

Conferido no Fusion em 06/12/2026, todos `ok: true` na validação com `CURVA = True`:
reto 8,3 s (primeira rodada, Fusion frio); facetado reto do F5, regressão, 1,8 s;
spline 1,3 s; spline sem pé com dreno de 6 mm 1,1 s; spline + octógono
torcido 45° (20 seções, balanço 37,6°) 11,5 s; reto + hexágono torcido 30° (13 seções,
18,8°) 4,7 s; modo vaso em spline 1,1 s (um corpo, um shell). Fora por enquanto:
nervuras e canais seguindo a spline (o script recusa e pede `'lisa'` ou `'facetado'`).

---

## Desenho do usuário (SVG/DXF) como sketch

Só com arquivo que o **usuário entregou** e cuja autoria passou pela triagem (logo dele
ou licenciado; caso A de `limites.md`). A skill não gera o SVG: importa, e a peça nasce
no Fusion como qualquer outra. Ponto de partida pronto: `modelos/logo_relevo.py` (placa
com o desenho em relevo ou embutido, uma cor por grupo).

```python
plano = kit.plano_em(root, 'base')                     # topo da placa
d = kit.importar_desenho(root, ARQUIVO, plano, 60.0)   # 60 mm de largura, proporção mantida
if d['nivel_traco'] == 'erro':                          # traço < 0,4 mm: não imprime
    raise RuntimeError(d['aviso_traco'])
slots, aviso = kit.slots_dos_grupos(d['grupos'], CORES, '#FFFFFF', '#000000', 4)
corpos = kit.extrudar_grupos(root, [g['perfis'] for g in d['grupos']], 'relevo')
# 'embutido': corpos = kit.embutir_grupos(placa, perfis, 4), depois do acabamento_topo
for grupo, s in zip(corpos, slots):
    for i, b in enumerate(grupo):
        b.name = f'slot{s["slot"]}_desenho_{i + 1}'
        kit.colorir(b, s['cor'])
```

Por dentro:

- **SVG:** `importManager.createSVGImportOptions(caminho)` e `importToTarget(opcoes,
  sketch)`: o alvo é o sketch, criado antes no plano. As cores saem do arquivo, não do
  Fusion: `kit.grupos_svg(texto)` lê o `fill` de cada forma (atributo, `style`, `<style>`
  com `.classe`, herdado do `<g>`; sem `fill`, preto) ou, com duas camadas do Inkscape ou
  mais, a camada. Cada grupo é importado de uma cópia temporária do SVG só com as formas
  dele (`kit.svg_do_grupo`), com o mesmo `viewBox` e as mesmas transformações: o Fusion
  mantém as coordenadas do arquivo (px a 96 dpi), então os grupos caem alinhados.
  `<text>`, `<image>` e `<use>` ficam de fora com aviso (texto precisa virar curva antes).
- **DXF:** `createDXF2DImportOptions(caminho, plano)` e `importToTarget(opcoes, root)`:
  um sketch por layer em `opcoes.results`, e o nome da layer é a chave do grupo (`CORES`
  leva a layer ao filamento). `isSingleSketchResult = True` junta tudo.
- **Escala:** caixa de todas as curvas, fator `LARGURA_MM / largura`
  (`kit.escala_desenho`) e o centro em (0, 0). `Sketch.copy(curvas, matriz, novo)` para
  um sketch novo, e o importado é apagado. Não use `Sketch.move` aqui: ele só aceita
  escala uniforme (a célula 2,2 da matriz também), e as linhas e os pontos importados vêm
  fixos (`isFixed`), com o ponto em (0, 0) preso à origem; o `move` devolve `True` sem
  mexer neles.
- **Perfis cheios:** o Fusion divide o desenho em regiões, e o furo do "o" também vira
  perfil. `kit.perfis_cheios` conta quantos contornos de fora cercam um ponto interno de
  cada perfil: par é cheio, ímpar é furo (regra par-ímpar; num SVG `nonzero` com os
  subcaminhos no mesmo sentido, um furo pode sair cheio).
- **Traço mínimo:** `kit.traco_dos_perfis` estima 2 × área / perímetro por mancha
  (perfis que dividem curva são uma mancha só), a mesma conta da tabela de fontes (D5):
  exato numa tira, por baixo num bloco. Abaixo de 0,8 mm vem `aviso_traco`; abaixo de
  0,4 mm, `nivel_traco: 'erro'`, com `largura_sugerida_mm`. A medida de verdade continua
  a do `scripts/validar.py`, no 3MF.
- **Cores e slots:** `kit.slots_dos_grupos` põe a base no slot 1 e cada filamento num
  slot; grupo com o mesmo filamento divide o slot; mais cores que `SLOTS` para com erro.
  Cor tirada do arquivo vem com aviso: passe por `cores.py snap` e grave em `CORES`.
- **Sobreposição:** o que o arquivo pinta depois fica por cima. `kit.extrudar_grupos`
  corta o corpo de cada grupo pelos dos grupos seguintes (Combine `Cut`, mantendo as
  ferramentas; o `bodies` do Combine traz as ferramentas junto, e elas ficam de fora da
  lista). A validação 1c dá `interferencias: []`.

Conferido no Fusion em 06/12/2026 com as fixtures de `tests/fixtures/` (quadrado,
barra e círculo em duas cores no SVG; quadrado e círculo em duas layers no DXF): relevo e
embutido com `ok: true` na validação.

---

## Placa de calibração

Uma vez, antes de confiar nas medidas de encaixe. ~12 g, ~40 min.

Placa 90 × 50 mm, altura `34 * camada` (4,08 mm), cantos com fillet de 3 mm,
um corpo `slot1_calibracao`:

- Fileira de cima (y = +14 mm), furos de **4 · 6 · 8 · 10 · 12 mm** em
  x = −34, −20, −5, 12, 31 mm, modelados no nominal.
- Embaixo (y = −12 mm): furo de **20 mm** nominal em x = −25 e furo de
  **20 mm + 2 × 0,2** (folga justa) em x = 5 — o par mostra se a folga padrão
  basta para um pino de 20 mm.
- Quatro paredes de 8 mm de comprimento com **0,8 · 1,2 · 1,6 · 2,4 mm** de
  espessura, em x = 22, 27, 32, 37 mm, y = −12 — mostram o que o slicer
  imprime de verdade.

Meça os furos no paquímetro. O desvio sistemático (furo saindo, por exemplo,
0,15 mm menor em todos) é a **folga de processo** da máquina: grave no
parâmetro `folga` das peças seguintes e anote no seu perfil.
