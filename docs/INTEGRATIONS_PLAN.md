# Plano técnico de integrações

Priorizar a recuperação verificável da instalação e um calendário de rotinas. Em seguida, usar o Home Assistant como primeiro consumidor de uma API pequena, de leitura. Webhooks e canais de aviso adicionais entram quando houver um fluxo familiar que se beneficie deles.

## O que o KinKudos já oferece

| Área | Base existente | Reaproveitamento na Fase 14 |
| --- | --- | --- |
| Recuperação | No Compose padrão, o agente isolado copia SQLite e mídia com restic, agenda o backup diário, tenta novamente após falhas e executa verificações de integridade. O painel mostra o estado e permite ao administrador disparar uma cópia. | Usar o mesmo agente e os snapshots existentes. Automatizar a preparação e a verificação de uma restauração em destino separado. |
| Calendário | As ocorrências registram data local, hora sugerida e prazo. Os modelos de atribuição têm cadência, pausas, férias e execução no fuso familiar. | Exportar ocorrências já atribuídas. Usar as regras dos modelos quando houver uma etapa de projeção de rotinas futuras. |
| API | Existem JSONs internos para atualizar telas, um endpoint de saúde e o CSV parental por criança e período. A instalação tem uma configuração familiar única. | Reutilizar consultas e regras de acesso. Definir um contrato próprio de integração para que alterações nas telas não quebrem consumidores externos. |
| Avisos | O Web Push já usa preferências por perfil infantil. O SMTP configurável já atende à recuperação de senha e ao feedback. | Reaproveitar os eventos e o SMTP para um canal parental adicional, caso haja demanda. A entrega Web Push atual é de melhor esforço e serve às telas e aos avisos do produto. |
| Controles | O app distingue sessões de responsáveis, convidados e crianças. Há pareamento de dispositivos, permissões administrativas e controles de destinos de saída. | Usar as permissões atuais na configuração e dar a cada integração sua própria credencial limitada e revogável. |

[Arquitetura](ARCHITECTURE.md) · [Agente de backup](../scripts/backup_agent.py) · [Ocorrências e modelos de atribuição](../economy/models.py) · [Recorrências](../economy/services.py) · [Exportação](../economy/views/parent_export.py) · [Web Push](../economy/push.py) · [SMTP](../economy/email_config.py) · [Permissões](../economy/auth.py)

## Sequência recomendada

| Ordem | Entrega | Resultado verificável |
| --- | --- | --- |
| 1 | Ensaio automatizado de restauração | Restaurar uma cópia selecionada e verificar banco e mídia em uma instalação isolada. |
| 2 | Calendário iCalendar | O responsável baixa os compromissos das missões já atribuídas para uma criança e um período. |
| 3 | API de leitura e piloto no Home Assistant | Um sensor consulta a contagem de pendências com uma credencial exclusiva para essa integração. |
| 4 | Webhooks de saída | Entregar um evento confirmado a um consumidor que precise reagir antes da próxima consulta da API. |
| 5 | Notificações externas | Testar um resumo por e-mail para responsáveis se o Web Push deixar uma lacuna no uso real. |
| Futuro | Assistentes de voz e sincronização bidirecional | Reavaliar diante de um caso concreto que justifique as permissões e a manutenção extras. |

O ensaio de restauração e o calendário podem avançar de forma independente. Se a instalação usa uma variante sem o agente, como o catálogo Hostinger descrito na arquitetura, confirmar o caminho de recuperação dessa variante antes de planejar um ensaio com restic. [Arquitetura de implantação](ARCHITECTURE.md) · [Manual de implantação](../deploy/README.md)

## 1. Backup e restauração

- O comando administrativo `rehearse_restore` seleciona um snapshot do restic, extrai SQLite e mídia em uma área privada e verifica integridade, chaves estrangeiras, migrações e leitura dos anexos referenciados pelo banco. O resultado do último ensaio tem data e identificador de snapshot próprios, em arquivo separado do estado do backup agendado.
- A cópia é validada em um diretório novo por um processo de verificação local, sem iniciar o servidor web ou os processos de envio. O acesso ao repositório usa as credenciais já configuradas no agente. A cópia de teste é removida ao terminar, com opção de conservar uma cópia aprovada para inspeção. Uma verificação em servidor de teste e eventual ativação da cópia continuam sob responsabilidade do administrador.
- O ensaio cobre snapshot íntegro, banco ilegível, mídia ausente, destino ocupado e versão incompatível. O procedimento operacional descreve os segredos e arquivos de implantação que devem ser recuperados à parte. [Operação de backups](site/security/backups.md) · [Comando e procedimento](../deploy/README.md#restore-drill)

## 2. Calendário de rotinas

- Começar com download `.ics` no painel do responsável, com seleção explícita da criança e do período. Exportar somente ocorrências atribuídas e visíveis para esse responsável. Usar um rótulo discreto por padrão, como “Rotina familiar”, e oferecer os títulos das missões como escolha explícita na exportação. Excluir mensagens, evidências, consequências, saldos e XP.
- Resolver datas no fuso familiar. Exportar como evento de dia inteiro quando houver só uma data civil. Usar a hora sugerida como início quando estiver definida e converter o horário para UTC depois de interpretá-lo no fuso correto. Se a única hora for o prazo, identificar o evento como vencimento. Usar identificadores estáveis por ocorrência, independentes de título, data de exportação e idioma.
- Validar `America/Sao_Paulo`, virada de dia, outro fuso com horário de verão, eventos de dia inteiro, acentos e exportação repetida. O arquivo é uma fotografia do período. Avaliar uma assinatura revogável se a família precisar de atualização automática. Se houver projeção de rotinas, testar férias, pausa, meses curtos e como a previsão dá lugar à ocorrência criada. [Especificação iCalendar](https://www.rfc-editor.org/info/rfc5545/)

**Entrega implementada.** Em **Histórico → Exportar calendário de missões**, o responsável escolhe uma criança e as duas datas, inclusivas no calendário familiar. A data da ocorrência determina a inclusão no período, inclusive quando seu horário em UTC cai no dia seguinte. Atribuições legadas sem ocorrência usam a data da atribuição como evento de dia inteiro. Missões canceladas ou puladas ficam fora.

O arquivo usa **Rotina familiar** por padrão. O responsável pode incluir títulos das missões comuns. Os títulos de missões surpresa continuam ocultos. Os eventos são marcados como privados, são exportados sem alarmes e mantêm o mesmo identificador em novas exportações. Se o prazo for a única hora, o evento aparece com o rótulo **Prazo**. Quando o período está vazio, o painel avisa e conserva os filtros. [Exportação no painel](site/parents/history.md#mission-calendar)

## 3. API documentada e Home Assistant

A API `GET /api/v1/pending-requests/` retorna a contagem da fila parental.
O administrador emite e revoga credenciais em **Configurações → Tokens de integração**.
Cada token expira em 90 dias e permite até 60 consultas por minuto.
O piloto usa um sensor REST com o token em `secrets.yaml`. [Contrato OpenAPI](pending-requests.openapi.yaml) · [Configuração do piloto](HOME_ASSISTANT.md)

- Propor uma API versionada com um primeiro recurso de leitura para a contagem de pendências parentais. Usar as mesmas regras de contagem do painel e publicar contrato OpenAPI, códigos de resposta e exemplos sintéticos. Manter poucas informações na resposta para que a contagem possa ser usada em painéis ou automações domésticas.
- Configurar a integração em sessão autenticada de responsável administrador. Emitir um token exclusivo com escopo de leitura, validade, revogação e armazenamento do verificador em vez do token em claro. Impor limites de consulta e registrar operações administrativas sem credenciais ou conteúdo infantil. As ações de missão, aprovação e economia continuam nos fluxos autenticados que já as validam.
- Testar como sensor REST do Home Assistant usando acesso privado ao KinKudos e segredo próprio no Home Assistant. Um caso inicial é exibir no painel doméstico a quantidade de solicitações aguardando um responsável. Validar contagem zero, credencial revogada, indisponibilidade e recuperação sem confundir falha de conexão com ausência de pendências. [Sensor REST do Home Assistant](https://www.home-assistant.io/integrations/sensor.rest/)

## 4. Webhooks e canais externos

- Começar por um evento de interesse parental, como a chegada de uma solicitação de aprovação, com identificador estável, tipo, versão e horário. Propor uma fila persistente registrada na mesma transação da mudança e processada depois em segundo plano. Entregar pelo menos uma vez com limite de tentativas e chave de deduplicação. Testar rollback, repetição, timeout e reinício entre envio e confirmação. Reaproveitar os pontos do fluxo que hoje disparam avisos, com um mecanismo de entrega próprio.
- Assinar o corpo e o horário com segredo por destino. Oferecer teste de conexão com evento sintético, revogação e histórico resumido de entregas. Validar destinos de saída e limitar tempo de conexão. Usar HTTPS para destinos externos e tratar conexões locais com Home Assistant como uma configuração explícita do administrador. Confirmar que o consumidor verifica a assinatura e deduplica os eventos antes de ligar uma automação. [Validação de entregas assinadas](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries) · [Webhooks no Home Assistant](https://www.home-assistant.io/triggers/webhook/)
- Se houver demanda por e-mail externo, testar um resumo opcional para destinatários responsáveis escolhidos explicitamente, no horário familiar, com contagens e link para o painel autenticado. Reaproveitar SMTP e evitar avisos repetidos pelo mesmo canal e período. Telegram, Discord e assistentes de voz ficam para avaliação posterior. Se houver um piloto de voz, começar por leitura de informação genérica e exigir uma decisão explícita antes de habilitar qualquer exposição em alto-falante compartilhado. [Configuração SMTP](site/administration/smtp.md)
