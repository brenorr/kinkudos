# Plano técnico de conquistas e eventos

As medalhas reconhecem o que a criança já fez nas missões e aventuras.
As medalhas com critérios verificáveis são concedidas automaticamente.
Conquistas especiais, cooperativas e personalizadas passam pela aprovação
de um guardião. Uma medalha não altera XP, saldo ou regras das missões.

## Fontes e regras iniciais

| Conquista | Evidência proposta |
| --- | --- |
| Primeira missão e 10 missões concluídas | Contar ocorrências distintas em `MissionOccurrence` com estado concluído e crédito correspondente pela chave `mission:<id>`. Um crédito de zero moedas também conta. |
| Habilidade praticada | Contar créditos distintos com uma marcação da habilidade em `SkillPractice`. Repetir a leitura do mesmo crédito não aumenta a contagem. |
| Explorador iniciante | Atingir o nível 3 pelo cálculo atual de XP e nível. |
| Primeira aventura | Concluir o primeiro capítulo registrado em `ChapterCompletion`. Uma medalha de campanha completa pode usar `CampaignRun` concluída. |
| Aventura em família | Usar uma missão cooperativa concluída e o registro de participantes. O guardião confirma que a atividade aconteceu em conjunto. A autoria ou o texto dos participantes, sozinho, não comprova participação. |
| Amigo dos animais | Concluir um capítulo acompanhado de um mascote, com `ChapterCompanion` vinculado à conclusão. |
| Grande descoberta | A criança ou o guardião indica uma missão, um capítulo ou uma sessão encerrada da própria criança e descreve o que merece reconhecimento. O guardião decide. |

Conservar os exemplos restantes do roadmap como opções de catálogo.
Para **Mestre do inventário**, a proposta é contar cosméticos distintos
adquiridos em `UnlockGrant`, sem exigir compras. As conquistas
automáticas podem considerar registros anteriores já comprovados.
Preservar o histórico legado sem uma ocorrência equivalente e evitar
inferências a partir de títulos, descrições do extrato ou texto livre.

[Missões e créditos](MISSIONS_PLAN.md) · [Progressão](PROGRESSION_PLAN.md) · [Campanhas](CAMPAIGNS_PLAN.md) · [Mascotes](PETS_PLAN.md)

## Catálogo e concessão

- Manter uma definição com código estável, nome, descrição, ícone,
  critério, limiar e modo de aprovação. Permitir regras predefinidas e
  uma descrição livre para conquistas especiais. Ao alterar uma regra
  publicada, criar nova versão e preservar a definição usada em
  pedidos e concessões anteriores.
- Guardar a concessão por criança e código de medalha, com versão do
  critério, data e referência à evidência. Prever unicidade no banco
  por criança, código e edição do evento, quando aplicável. Reconciliar
  após os fluxos de conclusão e em uma rotina reaplicável. Uma
  falha no reconhecimento deixa a missão ou aventura concluída.
- A migração pode liberar medalhas objetivas já merecidas sem push
  ou animação retroativa. Recusa de um pedido, pausas, ausência e
  estorno de moedas não retiram medalhas. Se uma conquista conceder
  um cosmético fixo, reaproveitar a propriedade única em `UnlockGrant`
  e registrar sua origem. Se a criança já tiver o item, conservar a
  concessão original e registrar a medalha normalmente.

## Aprovação dos guardiões

1. Na área **Conquistas**, oferecer um pedido de reconhecimento com a
   descrição curta e uma referência opcional conforme a regra. Para
   conquistas cooperativas, exigir uma atividade concluída da própria
   criança. O guardião também pode propor uma conquista personalizada
   pelo painel.
2. Reaproveitar a fila parental e suas notificações, com um tipo de
   pedido de conquista. A proposta inicial reserva a decisão a
   responsáveis com conta completa. Cuidadores mantêm suas permissões
   atuais nas demais filas. Validar criança, regra e evidência a cada
   decisão, inclusive ao acessar um link direto.
3. Permitir aprovar, recusar ou pedir ajuste. O pedido de ajuste mantém
   a mesma identidade após o reenvio. Aprovação e concessão ficam na
   mesma transação. Um pedido repetido ou duas aprovações concorrentes
   produzem uma medalha e um único aviso. O guardião pode deixar um
   elogio opcional no mural.

[Fluxos dos guardiões](GUARDIANS_PLAN.md) · [Fila atual](../economy/views/parent_dashboard.py)

## Eventos e experiência infantil

- Um evento temático reúne medalhas de uma edição com datas no fuso
  familiar. Mostrar o período em texto. Para missões, usar a data
  local da ocorrência para verificar a participação e exigir a
  conclusão. Uma aprovação depois do período continua válida para
  uma missão realizada na janela. Para aventuras, usar a data local
  da conclusão do capítulo. O evento encerrado fica no histórico.
- Mostrar **Conquistas** no painel infantil com medalhas recebidas,
  progresso verificável e solicitações em andamento. Usar texto
  para estados e critérios. Oferecer uma celebração opcional, com
  alternativa estática e sem som obrigatório. Os eventos dispensam
  ranking, sequências diárias e perda de progresso por ausência.

## Verificação prevista

- Migrar uma base representativa da Fase 10. Reconciliar duas vezes e
  conferir medalhas retroativas, estados preservados e economia intacta.
  Incluir ocorrência com zero moedas, pedido pendente, revisão,
  atividade cooperativa sem confirmação e capítulo concluído.
- Testar acesso entre irmãos, permissões de responsável e cuidador,
  reenvio após pedido de ajuste, duas aprovações concorrentes e
  concessão de um cosmético já adquirido.
- Testar viradas de data em `America/Sao_Paulo`, aprovação depois do
  término do evento e uma edição posterior do mesmo tema. Conferir
  o histórico, a fila e a celebração em pt-BR, em celular e tablet.


## Implementação

- A migração `0046_achievement_events` instala o catálogo e concede as
  medalhas elegíveis a partir do histórico da Fase 10, sem enviar
  notificações. A referência registra o critério e a contagem usada.
  Pedidos aprovados registram também os identificadores das atividades
  indicadas. O comando `python manage.py reconcile_achievements` pode
  reaplicar a verificação sem duplicar concessões.
- A área **Conquistas** do painel dos guardiões permite publicar
  edições temáticas e adicionar medalhas por missões ou capítulos.
  Cada edição guarda o fuso familiar escolhido no momento da criação e
  aparece no histórico depois de encerrar. O guardião pode indicar um
  cosmético existente como recompensa fixa e propor uma medalha
  personalizada para uma criança.
- A página infantil permite rever o histórico, acompanhar pedidos e
  celebrar uma medalha ao escolher a opção. A celebração é silenciosa
  e respeita a preferência por movimento reduzido.
