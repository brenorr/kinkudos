# Plano técnico de mascotes virtuais

O mascote acompanha a criança nas aventuras. A primeira espécie proposta
é a raposa kawaii que já aparece ao equipar a **Raposa companheira**. Seu
visual aprovado serve de base para as variantes e para uma celebração
curta. Dragão, gato mágico, coruja, fênix e unicórnio podem usar o mesmo
modelo quando tiverem arte própria.

[Arte da raposa](../static/character/kawaii-v1/fox-companion.webp) · [Composição atual do personagem](../templates/economy/includes/character_stage.html)

## Adoção e inventário

- Proposta de oferecer uma adoção inicial da raposa sem custo, em
  **Meu personagem → Mascote**. Se a criança já comprou a Raposa
  companheira, a adoção usa a concessão existente. Quem já equipou a
  raposa continua a vê-la, inclusive antes de escolher um nome.
- Reaproveitar `LevelUnlock`, `UnlockGrant` e o encaixe **Mascote**.
  Criar um perfil de mascote ligado à concessão da criança, com espécie,
  nome opcional e escolhas visuais. Garantir unicidade por concessão.
  A adoção cria a concessão só se ela estiver faltando, na mesma
  transação em que cria o perfil. Repetir a ação abre o mesmo mascote.
- Proposta de retirar a oferta da raposa da loja virtual quando a
  adoção estiver disponível. Preservar compras, extrato e equipamento.
  Habilitar renomear, equipar e desequipar pelas ações da própria
  criança. Usar **Raposa** como nome de exibição até que ela escolha
  outro.
- Manter aparência e acessório do mascote no próprio perfil. Proposta
  inicial de duas pelagens, a original e uma alternativa, mais um
  lenço opcional. A criança escolhe entre as opções já desbloqueadas.
  As aparências usam a mesma silhueta, e o lenço é desenhado sobre a
  pose aprovada para evitar problemas de encaixe.

[Inventário](INVENTORY_PLAN.md) · [Propriedade e equipamento](../economy/models.py) · [Loja virtual](REWARD_SHOPS_PLAN.md)

## Participação e evolução

1. No capítulo atual, oferecer **Levar meu mascote** quando houver
   um mascote adotado e equipado. Registrar explicitamente qual
   acompanha aquele capítulo. Conservar a escolha durante a pausa
   e mostrar sua presença no mapa e nas sessões narradas vinculadas.
   O guardião pode incluí-lo na história. A participação é opcional.
2. Quando o capítulo gerar um `ChapterCompletion`, conceder
   experiência ao mascote escolhido. Usar um registro único por
   conclusão, com referência ao mascote e ao valor. Gravar na mesma
   transação da conclusão ou reconciliar pelo mesmo registro único.
   Trocar o mascote equipado depois da conclusão mantém a autoria
   do avanço. Seguir o mesmo vínculo ao retomar uma campanha.
3. Proposta inicial de **1 ponto de experiência de mascote por
   capítulo**, com lenço no primeiro ponto e pelagem alternativa no
   segundo. Derivar os desbloqueios da experiência acumulada. A
   contagem começa na Fase 10 e usa capítulos com participação
   registrada. O histórico anterior continua visível.
4. A experiência do mascote é independente do XP e do saldo da
   criança. Uma missão vinculada mantém o crédito atual. A sessão
   narrada mantém suas regras. Concluir o capítulo vale uma única
   vez, mesmo com reenvio, pausa, dois dispositivos ou atividades
   concluídas ao mesmo tempo.

[Campanhas e retomada](CAMPAIGNS_PLAN.md) · [Conclusão de capítulos](../economy/campaigns.py)

## Interações e cuidado

- Começar com **Fazer carinho** e **Cumprimentar**, com resposta visual
  ou em texto. Oferecer uma celebração curta no desbloqueio, com
  alternativa estática quando o dispositivo solicitar movimento
  reduzido. Essas ações não movimentam experiência, moedas ou XP.
- O mascote mantém seu progresso durante ausências e pausas. Ele
  não morre, não adoece e não perde evolução por tarefas incompletas.
  A interface dispensa barras de fome, lembretes de cuidado e
  mensagens de culpa.

## Verificação prevista

- Atualizar uma base com raposa comprada e equipada, raposa comprada
  e guardada, e criança sem a raposa. Conferir preço histórico, saldo,
  concessão e escolha equipada. Repetir a adoção em dois dispositivos.
- Concluir um capítulo com e sem mascote, pausar e retomar, trocar o
  item equipado e repetir a conclusão. Conferir um único crédito de
  mascote e nenhum lançamento novo de moedas ou XP infantil por essa
  participação.
- Conferir os limiares, o acesso por criança e o bloqueio de opções
  ainda fechadas. Validar a raposa original, a pelagem alternativa
  e o lenço na coleção, na prévia e na sessão narrada em celular e
  tablet. Testar as interações com movimento reduzido.

## Entrega da Fase 10

Em **Meu personagem → Mascote**, a criança pode adotar a raposa
gratuitamente e escolher seu nome. A migração desativa a oferta
antiga. A adoção reaproveita uma raposa comprada sem alterar seu
lançamento ou equipamento. É possível ver a raposa já equipada
antes de adotá-la como mascote de aventuras.

O vínculo do capítulo guarda o mascote escolhido. Quando a conclusão
é registrada, o mesmo vínculo passa a apontar para ela. A experiência
soma um ponto por vínculo concluído. O lenço é liberado no primeiro
ponto e a pelagem dourada no segundo. O mascote selecionado aparece
nas sessões narradas do capítulo.

A suíte completa passou com 569 testes. Uma atualização de uma base
SQLite com a raposa comprada e equipada preservou a concessão, o
equipamento e o lançamento. A tela em pt-BR foi conferida no Firefox
com a preferência de movimento reduzido.

[Raposa aprovada](../static/character/kawaii-v1/fox-companion.webp) · [Variante com lenço](../static/character/kawaii-v1/fox-scarf.webp) · [Pelagem dourada](../static/character/kawaii-v1/fox-gold.webp) · [Pelagem dourada com lenço](../static/character/kawaii-v1/fox-gold-scarf.webp)

<details>
<summary>Prompt usado na ferramenta integrada para as variantes</summary>

> Create one wide 3-column transparent game sprite comparison atlas using the provided approved kawaii fox as exact identity, contour and pose reference. Three equally sized cells with generous transparent margins and gutters, no dividers. Repeat exactly the same compact curled fox silhouette, closed happy eyes, calm smile, pricked ears, fluffy tail, cream cheeks and tail tip, hand-drawn smooth dark contour. Left cell: original orange fur, plus a short teal triangular neck scarf tucked below the chin, unmistakably visible in the small gap above the tail. Center cell: muted honey-gold coat instead of orange, no scarf. Right cell: same honey-gold coat as center with same teal scarf as left. Preserve cream markings, scale and geometry in all three sprites. All body parts inside their cell. No ground, no background, no cast shadow, no text. Transparent alpha.

</details>
