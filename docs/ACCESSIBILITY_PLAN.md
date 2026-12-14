# Plano técnico de experiência de usuário e acessibilidade

A primeira entrega concentra-se em **Hoje → Missão → Modo de foco**. A criança pode ver o que fazer agora, retomar o que já marcou e pedir ajuda sem perder o contexto. A navegação deve funcionar com toque, teclado ou leitor de tela.

## O que já existe e pode ser reaproveitado

| Área | Base atual | Ajuste proposto |
| --- | --- | --- |
| Painel infantil | O painel já lista missões atribuídas, revisões, respostas dos guardiões, personagem, aventuras e conquistas. O CSS já adapta componentes a telas estreitas. | Dar prioridade à missão em andamento, à revisão solicitada e à lista de missões do dia. Agrupar atalhos de RPG e recompensas em áreas secundárias previsíveis. |
| Missão | A tela renderiza instruções, checklist, ajuda, prazo e envio. O checklist usa seções expansíveis e grava os índices em `MissionOccurrence.checked_steps`. Hoje a primeira seção abre mesmo quando já foi concluída. | Criar uma apresentação opcional com uma etapa por vez, progresso em texto e acesso a todas as etapas. Reutilizar o salvamento e as transições existentes. |
| Temporizador | A missão pode trazer uma duração configurada. O JavaScript já inicia e pausa a contagem, que hoje fica na memória da página. | Mostrar tempo e estado com clareza, permitir ocultar ou reiniciar e manter a contagem ao recarregar a mesma aba. |
| Sons e movimento | O painel tem um botão de som que grava `kinkudos-sound` no navegador. Confetes e celebrações têm verificações pontuais de movimento reduzido. | Aplicar a preferência de forma consistente e manter confirmação visual estática quando o efeito estiver desligado. |
| Aparência, PWA e notificações | Há temas infantis, aparência do personagem, esquema claro/escuro via CSS, manifesto, service worker e controle Web Push no painel. | Separar esquema de cores do tema RPG, verificar instalação e permitir escolher os tipos de aviso para cada perfil. |

[Painel infantil](../templates/economy/child_dashboard.html) · [Missão](../templates/economy/mission.html) · [Estilos](../static/css/app.css) · [Interações](../static/js/app.js)

## 1. Fluxo principal no celular e no tablet

- Começar com uma coluna e uma ação principal por bloco. No tablet, usar uma segunda coluna para contexto quando houver espaço, mantendo a ordem de leitura. Em retrato e paisagem, garantir que teclado virtual, cabeçalho e controles fixos deixem visível a ação em foco.
- Dar às ações principais alvos de pelo menos **44 × 44 pixels CSS**. Verificar reflow a **320 pixels CSS**, zoom de texto a 200%, contraste em claro e escuro, foco de teclado visível e ordem coerente. Usar texto e ícones com rótulos para estados como “Etapa concluída” e “Aguardando aprovação”. [WCAG 2.2](https://www.w3.org/TR/WCAG22/) · [Orientação de reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow)
- Manter atalhos consistentes para voltar às missões ou ao mapa quando a missão pertence a uma aventura. Depois do fluxo principal, verificar seleção de perfil, personagem e inventário, mascote, mapa, sessão narrada, conquistas e tarefas do responsável em telas estreitas. Reaproveitar a navegação e os componentes existentes em cada tela.

## 2. Modo de foco na missão

- Usar a rota atual da missão com uma opção de apresentação, por exemplo `?view=focus`. O servidor renderiza a primeira etapa pendente a partir de `checked_steps`. A criança também pode voltar uma etapa ou abrir a lista completa. Uma missão sem checklist mostra as instruções e a próxima ação. Uma ocorrência com todas as etapas feitas mostra a ação de envio quando ainda estiver disponível.
- Mostrar título, “Etapa X de Y”, instrução da etapa, **Marcar etapa**, **Pedir ajuda** e **Ver todas as etapas**. Mostrar o botão de envio quando apropriado, com comentário e foto opcionais no fluxo já existente. Estados de espera, revisão, conclusão e prazo continuam visíveis com os rótulos atuais.
- Salvar uma etapa pelo fluxo autenticado que já valida a ocorrência, o estado e o prazo. Se o foco enviar apenas uma etapa, aplicar a alteração sobre o checklist mais recente dentro da transação existente, com ação explícita de marcar ou desmarcar. O envio atual da lista completa continua disponível. Após o POST, retornar à mesma apresentação e só avançar depois da confirmação do servidor. Recarregar ou repetir a operação deve manter a etapa gravada sem duplicar ações.
- Manter a solicitação de ajuda junto à etapa e exibir o estado ou a resposta do guardião na própria tela. O app já adia recargas automáticas quando um formulário está em edição. Ampliar essa proteção para o temporizador em uso e para leitura ativa, apresentando um aviso discreto de atualização quando necessário.
- O temporizador começa por escolha da criança. Oferecer iniciar, pausar, retomar, reiniciar e ocultar. Guardar o estado temporário por perfil e ocorrência na aba. Após uma recarga, recalcular o tempo a partir do instante de término ou do saldo pausado. Ao chegar a zero, mostrar um aviso estático, sem submeter, pular ou bloquear a missão. O prazo da missão continua a ser validado pelo servidor. Anunciar alterações importantes de estado, sem anunciar a cada segundo.
- Manter os serviços atuais de aprovação, revisão e crédito. Entrar ou sair do foco, marcar etapas, pausar o temporizador ou pedir ajuda são ações distintas do envio da missão.

[Fluxos da missão](../economy/views/child.py) · [Validações e transições](../economy/missions.py) · [Plano de missões](MISSIONS_PLAN.md)

### Primeira entrega implementada

A seção **Hoje** dá acesso à missão em andamento e às revisões. Personagem, aventuras e conquistas ficam num grupo expansível. A opção de foco abre a primeira etapa pendente, permite consultar outras etapas e grava alterações individuais no checklist já existente. A resposta do guardião aparece na missão. Quando chega uma atualização, a página oferece atualizar e protege formulários em edição. O temporizador pode ficar aberto ou oculto e guarda o tempo na mesma aba, separado por perfil e ocorrência.

## 3. Redução de estímulos e preferências

- No modo de foco, priorizar uma instrução por vez, reduzir elementos decorativos e usar confirmações estáticas e silenciosas. Oferecer um **Modo tranquilo** opcional fora dessa tela, com efeitos decorativos reduzidos e os estados de progresso ainda legíveis. Cada criança pode experimentar e voltar à apresentação anterior.
- Propor preferências separadas no perfil para apresentação tranquila, som, movimento e esquema de cores. Aplicar as escolhas já na renderização, para evitar um flash da apresentação padrão. Com movimento reduzido no sistema ou no app, usar alternativas estáticas para confetes, animações de celebração, transições de rolagem e efeitos do personagem. Reaproveitar a escolha de som já gravada no navegador enquanto o perfil estiver sem preferência explícita. Manter o tema e os cosméticos do personagem separados dessas escolhas.
- Oferecer **Ouvir instruções** apenas sob ação da criança, com **Parar** e texto sempre disponível. Usar a voz local no idioma da sessão quando o navegador disponibilizá-la. Interromper ao trocar de etapa ou sair. Quando a API ou a voz local adequada estiver indisponível, indicar isso com texto. O piloto usa apenas o conteúdo das instruções e das etapas. [Especificação Web Speech API, vozes de síntese](https://webaudio.github.io/web-speech-api/#speechsynthesisvoice)
- Reaproveitar a inscrição e o cancelamento do Web Push. Propor controles por categoria, começando por mensagens e revisões da criança e deixando celebrações como opção separada. Manter a lista de destinatários atual e os avisos internos acessíveis. Verificar a PWA instalada e no navegador. O service worker atual recebe notificações e sinaliza atualizações, com a navegação renderizada pela rede.

[Perfil infantil](../economy/models.py) · [Envio de notificações](../economy/push.py) · [Manifesto](../economy/views/system.py) · [Service worker](../templates/economy/service-worker.js)

### Segunda entrega implementada

Em **Configurações → Aparência e conforto**, cada criança escolhe o esquema de cores, o movimento, os efeitos sonoros e o modo tranquilo. O modo tranquilo simplifica a decoração e suspende efeitos sonoros e animações enquanto está ligado. O botão de som do cabeçalho grava a escolha no perfil. A configuração anterior do navegador continua valendo para perfis que usam a opção do navegador. O esquema de cores é aplicado na renderização e a redução de movimento do dispositivo continua valendo.

Na missão, **Ouvir instruções** lê o texto geral. No modo de foco, **Ouvir esta etapa** lê somente a etapa exibida. A leitura começa após o toque ou acionamento pelo teclado e usa uma voz local compatível com o idioma da sessão. **Parar leitura** interrompe a fala, assim como trocar de página ou recolher as instruções durante a leitura. O texto continua disponível quando o navegador não oferece uma voz compatível.

### Terceira entrega implementada

As telas de seleção de perfil, personagem e inventário, mascote, mapa, sessão narrada, conquistas e painel do responsável reaproveitam a navegação atual. As áreas revisadas ganharam ajustes de foco, espaço para toque e quebra de texto em telas estreitas. O mascote ganhou um atalho direto ao painel infantil.

Em **Notificações**, cada criança pode ajustar mensagens e respostas dos guardiões, revisões e decisões, missões atribuídas e lembretes, e celebrações e presentes. As categorias começam habilitadas para preservar os avisos existentes. O sino controla a inscrição do perfil aberto naquele navegador. Ao ativá-lo explicitamente em outro perfil no mesmo navegador, a inscrição passa para esse perfil. As escolhas de categoria valem para todos os dispositivos inscritos no perfil. As mensagens e revisões continuam acessíveis dentro do app quando o Web Push está desligado.

A PWA mantém a mesma identidade e abre no modo independente quando instalada. O botão de instalação aparece quando o navegador disponibiliza o comando. No Safari do iPhone ou iPad, ele mostra o caminho para adicionar o app à Tela de Início. Se a rede falhar ao abrir uma tela, o service worker mostra uma página genérica com **Tentar novamente**. As telas de cada perfil vêm da rede. [Orientações do WebKit](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados/) · [Orientações do Chromium sobre instalação](https://developer.chrome.com/docs/modern-web-guidance/guides/pwa/install-web-app)

No Chromium e no WebKit, nove vistas passaram pela verificação de reflow em 320, 390 e 810 px CSS em retrato, nas respectivas larguras em paisagem e em 390 px CSS com texto a 200%. A passagem incluiu o diálogo de PIN, a navegação até o inventário, a sessão nas duas interfaces e o formulário de tarefa aberto. No Chromium também foram verificados o foco e o retorno por teclado, a gravação das categorias e a recuperação da rota depois de uma queda de conexão. A ativação e o cancelamento do sino e o comando de instalação foram exercitados com as APIs do navegador simuladas.

## Sequência proposta e critérios de aceite

1. **Primeira entrega.** Ajustar o fluxo Hoje → Missão, o modo de foco, o checklist, a ajuda e o temporizador silencioso. Conferir situações sem checklist, com texto longo, missão atribuída, missão de campanha, revisão solicitada e aprovação. Testar recarga, duas abas, repetição de POST, prazo expirado e tentativas de acessar a missão de outro perfil. Confirmar que os créditos continuam únicos por ocorrência.
2. **Segunda entrega.** Adicionar preferências de aparência e estímulos e leitura de instruções. Conferir perfis diferentes no mesmo dispositivo, alteração do movimento reduzido no sistema, ausência de voz compatível, alto contraste e uso com teclado e leitor de tela.
3. **Terceira entrega.** Validar navegação nas telas secundárias e ajustar notificações e PWA. Conferir Safari no iPhone/iPad, Chrome no Android, VoiceOver e TalkBack, além de uma passagem com teclado no desktop. Testar modo instalado, conexão instável, permissões de notificações e retorno da suspensão. A matriz inclui 320, 390 e 810 pixels CSS e orientação retrato e paisagem.

A passagem em aparelhos físicos inclui instalação, retorno após suspender o app, entrega real de Web Push, VoiceOver e TalkBack.
