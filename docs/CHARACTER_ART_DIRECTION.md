# Proposta para o visual do personagem e dos cosméticos

Proponho uma direção kawaii para a aventura 2D, com proporções
compactas, formas arredondadas e expressões acolhedoras. O personagem
deve parecer pronto para explorar mesmo com todos os encaixes vazios.
As roupas e os equipamentos seguem a mesma linguagem visual e são
desenhados para acompanhar o corpo e a pose.

## O que precisa mudar

- A base atual usa círculo, retângulo e botas simples em CSS. Ao lado
  das peças com volume e textura, o rosto e o corpo parecem de outra
  ilustração. Isso fica especialmente visível na sessão de RPG,
  quando há só uma capa por cima da roupa padrão.
- Os objetos vêm de uma folha de ilustrações isoladas. A capa se
  ajusta por trás do torso, mas o cajado e o escudo ficam ao lado de
  um corpo sem braços visíveis. Em telas estreitas, escudo e raposa
  disputam espaço. O encaixe deve ser definido com a cena montada.
- O céu estrelado atual tem bastante textura e detalhe nas bordas.
  A composição precisa de um primeiro plano em que os pés, a
  lanterna e a raposa pareçam apoiados no mesmo chão.
- O pingente de bússola e o Broche da trilha, da Fase 9, usam a
  mesma imagem. O broche deve ganhar uma silhueta própria, legível
  mesmo na miniatura da coleção.

[Composição usada no personagem e nas sessões](../templates/economy/includes/character_stage.html) · [Ilustrações atuais](../static/character/cosmetics/)

## Direção visual proposta

**Personagem.** Ilustrar uma pessoa exploradora de corpo inteiro, com
cabeça ligeiramente maior, corpo compacto e botas arredondadas. Na pose
quase de frente, manter os braços afastados e as mãos visíveis. Usar olhos
expressivos, bochechas suavemente rosadas e sorriso discreto. A roupa
padrão pode usar tecido simples em tons de creme e ameixa.
As opções Violeta, Verde-musgo e Azul-oceano reaproveitam a mesma pose
e mudam detalhes da roupa. A classe aparece com seu nome e um pequeno
emblema no painel.

**Cosméticos.** Usar contorno suave, cores claras com contraste e um
detalhe fácil de reconhecer por peça. O chapéu tem aba arredondada e
estrela bordada, com espaço para os olhos. O cajado tem um cristal
bojudo e o escudo tem borda macia e um emblema largo. Ambos se alinham
às mãos. A capa de aventura tem gola arredondada e fecho de estrela.
A capa da floresta tem barra em forma de folhas. A túnica pode ter
bolsos arredondados, e a lanterna, uma luz âmbar suave. A bússola mantém
o formato circular com agulha, e o broche ganha uma folha larga com
detalhe em cobre. A coleção usa miniaturas com margem consistente
e mantém o nome e o estado **Equipado** em texto.

**Cenário e raposa.** Usar um fundo padrão claro e simples, com sombra
suave no chão. Para o céu estrelado, propor uma clareira em índigo
suave com lua pequena e vegetação baixa. A lanterna e a raposa ficam
nas laterais, livres da silhueta do escudo. A raposa tem orelhas
arredondadas, cauda volumosa e expressão calma, em pose estática.
Sua forma aprovada serve de referência visual para a Fase 10.

## Cena piloto e critérios de aprovação

1. Apresentar o mesmo personagem em três composições lado a lado.
   Mostrar a base com todos os encaixes vazios, uma combinação com
   chapéu, capa e cajado, e uma combinação carregada com túnica,
   escudo, lanterna, raposa e céu estrelado. Incluir uma faixa de
   miniaturas para comparar as duas capas, a bússola e o broche.
2. Aprovar a base antes de produzir todas as peças. Usar a pose
   final como referência de montagem. Reservar pontos fixos para
   cabeça, ombros, mãos, peito e chão. Separar a capa atrás do corpo,
   a roupa e os acessórios na frente, e o cenário no fundo.
3. Conferir as combinações em 320, 390 e 810 pixels, na coleção e na
   sessão de RPG. A criança deve reconhecer o que equipou em tamanho
   pequeno. Conferir se o personagem e os itens parecem pertencer à
   mesma ilustração kawaii, com olhos e mãos legíveis, raposa e escudo
   separados em tela estreita e peças equivalentes distinguíveis
   pela forma.
4. Na troca dos arquivos, manter os identificadores dos itens, os
   encaixes e as concessões. O redesenho reaproveita a composição
   compartilhada pelas telas e preserva foto, classe, aparência
   selecionada e itens equipados. Validar uma conta com peças
   ganhas por nível, compra e campanha.

## Prancha piloto

A primeira prancha reúne a base, o conjunto leve e o conjunto completo
para aprovação visual. A faixa inferior compara as duas capas, a
bússola e o Broche da trilha. [Prancha kawaii](design/kawaii-pilot-v1.png)

## Integração da arte aprovada

O personagem e as sessões narradas usam a mesma composição. As três
aparências variam a cor da roupa base. Os cosméticos mantêm suas
chaves, encaixes e concessões. O Broche da trilha usa uma arte própria,
resolvida pelo código existente do item. A raposa continua estática.
[Arquivos de produção](../static/character/kawaii-v1/)

<details>
<summary>Prompts de produção para a ferramenta integrada de geração de imagens</summary>

- Base
  > Approved reference is a style and identity reference. Extract/redraw ONLY the left explorer as one transparent, faithful full-body game sprite. Exact hairstyle, skin, eyes, ivory shirt, plum shorts and boots. Same relaxed A-pose, both hands open and visible. Perfect front view, centered with a small safe margin. Preserve approved proportions and expression. No accessories, scenery, ground shadow or lettering. True alpha.
- Folha de cosméticos
  > Approved reference is the art direction and item design reference. Create a single transparent production atlas, a regular 4 columns by 3 rows grid of mutually isolated sprites centered within exact equally sized cells, strict transparent gutters on every side, each item fits wholly within its cell, no guides or lettering. From left to right: row 1 star wizard hat, upright crystal staff, round wooden shield, teal tunic with rounded pockets and sleeves angled downward 35 degrees in the explorer A-pose; row 2 burgundy adventure cape with star clasp, green forest cape with leaf hem, brass circular compass pendant, copper-trimmed leaf brooch; row 3 amber lantern, calm sitting orange fox with fluffy tail, empty, empty. Faithfully match reference designs. Both capes for paper doll rear layer, flared, visible collar and distinctive hems. Hat shown front view. True alpha, no background, no cast shadows, no people.
- Cenário
  > Approved reference is the style reference. A wide landscape game backdrop only, closely matching the right panel: quiet kawaii storybook forest clearing at night, muted indigo starry sky and a small crescent moon, tree silhouettes at outer edges, quiet unobstructed grass foreground with room for a paper-doll and accessories. Same warm hand-drawn illustrated finish, restrained detail. No people, animals, items, lights or lettering.
- Túnica
  > Use the approved board as style reference. Create ONE isolated transparent sprite: the teal travel tunic beneath the green cape on the right. Teal shirt ONLY with vertically aligned central belt, brown buckle, rounded front pockets and short sleeves angled outward and slightly downward, front-facing. Entire upper chest visible, simple small teal neck opening, subtle cream sleeve cuffs. Every part above belt is plain teal except cuffs and small stitching. Absolutely no cape, collar overlay, mantle, leaf, brooch, person, arms, scenery, words or cast shadow. Closely match the original rounded kawaii drawing and trim. Transparent alpha.

</details>

### Encaixe do chapéu estrelado

Na prévia e na sessão narrada, o chapéu estrelado troca somente a
camada da cabeça por uma ilustração com o chapéu já vestido.
A miniatura do item continua isolada na coleção.

O encaixe do chapéu foi aprovado. Fica para uma revisão visual
posterior refinar a empunhadura do cajado e a posição do escudo
em relação à mão, usando o mesmo método de ilustração integrada
quando o encaixe em camadas não for suficiente.

<details>
<summary>Prompt usado na ferramenta integrada para o chapéu vestido</summary>

> Create one production sprite with true transparent alpha. Use image 1 as the exact explorer identity/angle, image 2 center panel as the approved design of the hat. Show ONLY the explorer's head including ears, hair, chin and just a sliver of neck below the jaw, already wearing the plum star wizard hat. Hat and the face must be one cohesive illustration. Keep the precise dark-brown bob, face dimensions, front-facing big brown eyes, warm medium skin and small smile from image 1. Dress the hat like the center panel: soft slanted brim tracing the crown of the hair, left side slightly higher, right side dipped, violet crown bends right, one gold star and dashed stitching. The hair emerges from under and naturally occludes the back brim. Forehead and eyes visible. No visible gap or oval underside between brim and head. Same hand-drawn kawaii render. Isolated neatly cropped neck with no shirt, shoulders, arms or torso, and no other objects, text, shadows or backdrop.

</details>

<details>
<summary>Prompt usado na ferramenta integrada de geração de imagens</summary>

> Use case: illustration-story. Create a landscape character design review board for an original kawaii cozy fantasy RPG. Professional hand-drawn 2D sticker-like art, gently rounded silhouettes, restrained thin aubergine outlines, soft controlled shading, attractive warm ivory and plum with muted moss and night indigo. Spacious editorial design. Three equal-width side-by-side panels above one continuous narrow cream comparison strip. Show the exact same child adventurer at the same scale in all three panels: warm medium-brown skin, short dark chestnut tousled bob, expressive dark brown eyes, subtle blush, gentle small smile, slightly oversized head, compact proportions. Nearly front-facing full body, both arms slightly out and visible, same pose and raised hand height in every panel, same foot baseline. Leave room around the artwork. Left panel on warm pale cream: plain everyday ivory shirt, simple plum shorts, belt and rounded brown boots, empty hands, no fantasy equipment. Center panel on muted pale lavender: the same base clothing plus an indigo wizard hat with rounded brim and stitched star, burgundy adventure cape with rounded collar and small star clasp, and a wooden staff with a rounded luminous lavender crystal clearly held in the character's right hand (image left). No shield or pet in middle. Right panel: the same character with the same hat and staff, coordinated teal tunic with rounded pockets, different moss-green cape with a leaf-shaped hem, rounded wooden shield held by the other hand, and a small leaf brooch at the chest. Simplified indigo starlit clearing and tiny moon. A softly glowing amber camp lantern grounded at lower left and a round calm orange fox with fluffy tail grounded at lower right, clearly separated from the shield. Keep all faces, hands and feet readable and no cropped gear. Bottom comparison strip has EXACTLY four isolated icons evenly spaced, in this order: burgundy rounded adventure cape with star clasp, distinctly cut green leaf-hem forest cape, round brass compass pendant with a dark needle, broad copper-accent leaf brooch. No text, labels, numerals, logos, watermarks, border decorations, gradients over faces or extraneous objects. Composition is a visual approval concept, not an app screen or sprite atlas.

</details>
