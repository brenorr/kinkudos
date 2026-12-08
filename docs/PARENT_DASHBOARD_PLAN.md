# Plano técnico do dashboard parental

O resumo diário mostra ao responsável o que aconteceu hoje, o que precisa de atenção agora e onde a rotina pode precisar de apoio. A primeira entrega usa a aba **Início** de `/parents/` e reaproveita os registros das Fases 3 a 11.

## O que já existe

- A aba **Início** já mostra as crianças, os pedidos de ajuda em missões e a fila de solicitações. A fila é renderizada por `pending_requests.html` e atualizada pelo endpoint `parent_pending_state`. Ela já inclui tarefas, recompensas e, para contas completas, conquistas.
- A aba **Histórico** já reúne movimentos de moedas, recusas de tarefas e resgates, decisões sobre propostas e movimentações de metas. Ela tem filtros por criança, tipo e período. O histórico pagina no banco e carrega os detalhes da página solicitada. Os resumos consultam as fontes diretamente.
- Os detalhes de aventuras, conquistas, consequências e loja já têm telas próprias. O resumo pode apontar para elas de acordo com a permissão da conta.

[View do painel](../economy/views/parent_dashboard.py) · [Template do painel](../templates/economy/parent_dashboard.html) · [Fila de solicitações](../templates/economy/includes/pending_requests.html)

## Primeira entrega — resumo diário

Adicionar uma seção compacta por criança em **Início**, com **Hoje** como data inicial, opção de consultar um dia anterior e filtro opcional por criança. Mostrar primeiro as ações que precisam do responsável, seguidas das atividades do dia selecionado. Ao escolher uma data passada, a fila continua visível como **Pendências atuais**, separada do histórico. Manter as ações de aprovação e os pedidos de ajuda nas interfaces já existentes.

| Informação | Fonte e regra |
| --- | --- |
| Missões concluídas | `MissionOccurrence` concluída com `completed_at` no dia e crédito correspondente da mesma criança pela chave `mission:<id>`. Contar uma vez por ocorrência, inclusive com zero XP ou zero moedas. Se a aprovação aconteceu em outro dia, mostrar também a data planejada, quando relevante. |
| Capítulos e campanhas concluídos | Contar os registros únicos de `ChapterCompletion` por `completed_at` e as campanhas concluídas de `CampaignRun` por `finished_at`. Exibir capítulos e campanhas separadamente. A missão vinculada continua visível na lista de missões, sem somar as duas categorias em um total de atividades. |
| Medalhas registradas | Usar `AchievementAward.granted_at`, com nome e edição do evento, quando houver. Uma medalha automática e uma aprovada pelo guardião entram pela concessão. Pedidos e cosméticos associados continuam nas áreas próprias. O horário identifica o registro da medalha, inclusive em migrações e reconciliações, e pode ser posterior à atividade que a originou. |
| Pedidos de ajuda | Usar `MissionHelpRequest.requested_at` para mostrar quais missões tiveram solicitação no dia. Contar ocorrências distintas e reaproveitar o aviso atual para pedidos abertos. |
| Aprovações e resgates pendentes | Reaproveitar a fila atual e seus estados. Uma missão aguardando aprovação entra na fila pela `TaskClaim`, inclusive quando originada antes da Fase 3. Distinguir solicitação de resgate aguardando decisão de resgate aprovado aguardando entrega. Identificar este último por `fulfilled_at` e `refunded_at` vazios e levar à área que já registra a entrega. |

O cálculo de datas usa o fuso familiar ativado por `FamilyTimezoneMiddleware`. Para timestamps, usar o intervalo da meia-noite local do dia selecionado até a meia-noite local seguinte, com o fim exclusivo. Em `America/Sao_Paulo`, isso permite que uma missão prevista para segunda-feira, aprovada na terça-feira, conte como conclusão na terça e continue associada à rotina de segunda.

Manter o acesso ao histórico legado no painel. `TaskCompletion` também é escrita pelas missões atuais e guarda uma linha por criança, tarefa e data. Somar seus registros às ocorrências inflaria o total e esconderia repetições válidas. Sessões narradas avulsas têm data de criação, mas ainda carecem de uma data de encerramento. Na primeira entrega, uma sessão aparece pelo capítulo que ajudou a concluir, quando houver. O campo `AchievementClaim.submitted_at` pode mudar no reenvio e o modelo carece de data de decisão. A fila mostra o estado atual, e a concessão é a evidência datada de aprovação.

## Integração e acesso

1. Preparar os dados num módulo de consulta separado da view do painel. Receber a data validada, o fuso ativo e os perfis obtidos via `accessible_children_qs(request)`. Opções explícitas de criança devem respeitar a mesma consulta. Uma seleção inválida ou fora do escopo deve mostrar erro, sem cair numa consulta mais ampla.
2. Renderizar um partial Django dentro de **Início**. Usar rótulos em pt-BR, números por categoria, poucos itens recentes por seção e links para os detalhes existentes. Uma categoria vazia pode mostrar um estado curto, como “Nenhuma missão concluída neste dia”.
3. Reservar o resumo consolidado, as aventuras e as medalhas às contas completas nesta entrega, seguindo as permissões atuais de aventuras e conquistas. Cuidadores continuam usando a fila e os fluxos que já têm para as crianças autorizadas. Fazer a verificação no servidor, inclusive para consultas diretas. A seção deve mostrar datas, títulos e estados. Fotos, anotações, justificativas e textos de sessões ficam nas telas de origem.
4. Calcular o resumo em leitura. Consultar por período e agrupar por criança no banco, com consultas em lote e limite nos detalhes. Evitar carregar todo o extrato, executar uma consulta por criança ou disparar reconciliações e créditos ao abrir a página. A atualização automática existente continua atendendo a fila. O resumo pode atualizar ao carregar a página ou trocar a data. A primeira entrega cabe nos modelos atuais, com índices adicionais condicionados a medições.

[Escopo de acesso](../economy/auth.py) · [Fuso familiar](../economy/middleware.py) · [Modelos](../economy/models.py)

A primeira entrega está disponível na aba **Início** para contas completas. As consultas retornam totais por criança e até cinco registros recentes por categoria. A fila mantém o recorte atual ao consultar datas passadas.

## Resumo semanal

A aba **Início** alterna entre dia e semana e conserva o filtro de criança. A semana começa na segunda e termina no domingo do calendário familiar. Na semana corrente, a tabela inclui os dias até hoje. Cada linha leva ao resumo diário da criança. As semanas anteriores exibem os sete dias.

Os totais por dia e por criança reaproveitam os mesmos critérios e datas do resumo diário. Pedidos de ajuda contam uma vez por ocorrência em cada dia e uma vez no total semanal, mesmo quando houve pedidos em dias diferentes. As pendências continuam com o recorte atual.

## Histórico de XP, moedas e consequências

A aba **Histórico** usa os filtros existentes de criança, atividade e período. Os tipos **Histórico de XP**, **Histórico de moedas** e **Histórico de consequências** também aparecem no filtro de atividade. A linha do tempo geral reúne essas fontes com as decisões e os eventos já exibidos.

- XP aparece pelo valor efetivamente recebido em `OccurrenceCredit`, na data de concessão. Uma missão com XP e moedas tem registros próprios para cada um.
- Moedas aparecem pelo valor efetivo de `LedgerEntry.delta`. Para filtros e ordenação vale a data contábil em `local_date`, com a data local de `created_at` para registros legados. Os atalhos de sete e trinta dias incluem hoje e usam dias do calendário familiar.
- A linha do tempo de consequências mostra o registro do episódio, a advertência, a proposta e a conclusão da reparação na data de cada ação. Débitos e estornos entram pelo extrato, uma vez por lançamento. O estorno tem data própria e referência ao lançamento original. A ação existente de estornar retorna aos filtros selecionados.

## Acompanhamento por rotina

O painel **Início** permite alternar para **Acompanhamento por rotina** mantendo o filtro de criança. A data selecionada encerra as quatro semanas do relatório, com Hoje como padrão. A janela usa a data local da ocorrência registrada. Para cada rotina, o painel mostra as ocorrências registradas, as conclusões com crédito confirmado e as ocorrências com pedidos de ajuda no período.

A rotina vem do registro histórico da missão. As tarefas do catálogo são agrupadas pelo identificador, mesmo quando o título muda. Missões sem tarefa vinculada são agrupadas pelo título dentro da rotina. Os destaques de ajuda reúnem os registros da mesma tarefa do catálogo entre rotinas e mostram até cinco tarefas por criança, com a contagem e o total de ocorrências. Pedidos repetidos na mesma ocorrência contam uma vez.

Algumas missões do catálogo só passam a ter uma ocorrência quando a criança as inicia. O painel usa os registros disponíveis e serve para ajustar rotinas e oferecer apoio.

## Orçamento mensal e configurações

A aba **Configurações** reúne atalhos para as seções existentes de família, contas e dispositivos, progressão e servidor. O formulário da loja real é compartilhado com a página de lojas, usa o mesmo fluxo de gravação e mantém o retorno à tela que iniciou a edição. Há acesso direto às ofertas virtuais, às entregas pendentes e às configurações de aventuras, conquistas e guardiões.

O orçamento usa os resgates efetivados no mês do calendário familiar, na moeda selecionada. A exibição e a aprovação compartilham a consulta de compromissos, que exclui resgates estornados. Resgates aguardando aprovação ficam na fila e não comprometem o valor. Resgates entregues continuam no comprometido. O painel mostra se a loja real está ativa, distingue orçamento em branco de orçamento zero e indica quando um limite reduzido fica abaixo do valor comprometido.

## Exportação de dados

A aba **Histórico** oferece **Baixar CSV** para contas completas. O arquivo usa os filtros aplicados de criança, atividade e período, incluindo todas as páginas do recorte. Quando o filtro abrange todas as crianças, a exportação inclui os perfis ativos acessíveis à conta.

O CSV usa UTF-8 com BOM, vírgula como separador, datas no formato `AAAA-MM-DD` e colunas separadas para XP e moedas. As linhas informativas deixam os valores em branco. Estornos aparecem com o próprio lançamento e o sinal do movimento. O arquivo contém data, criança, categoria e valores. Fotos, observações, justificativas, nomes de responsáveis e detalhes de evidências ficam nas telas de origem. O nome da criança recebe proteção contra interpretação como fórmula em planilhas.

[Economia](ECONOMY_PLAN.md) · [Consequências](CONSEQUENCES_PLAN.md) · [Loja de recompensas](REWARD_SHOPS_PLAN.md)

## Critérios de aceitação para a implementação

- Conferir “Hoje”, data anterior, datas inválidas e virada de meia-noite em `America/Sao_Paulo`, com eventos nos dois lados do limite.
- Contar uma missão repetida como ocorrência própria quando efetivamente concluída, mesmo sem crédito positivo. Verificar aprovação atrasada, tarefa legada, missão de campanha e capítulo que também concede medalha.
- Preservar pendências antigas e resgates existentes, inclusive com a loja real desativada. Conferir a fila atual ao consultar uma data passada.
- Validar autorização de responsáveis, cuidadores, contas expiradas e filtros de criança manipulados. Confirmar que abrir o resumo não altera saldos, créditos, medalhas ou estados das solicitações.
- Conferir a página em pt-BR no celular e tablet, a atualização já existente da fila e o número de consultas com várias crianças e um histórico longo.
