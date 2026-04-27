# Tarefa 6: Implementação de Filtro Antispam no JOTA (Concluída)

**Objetivo:** Evitar que o bot processe e responda a mensagens de canais de transmissão (listas de disparo, perfis comerciais) e mensagens promocionais. Isso visa reduzir o consumo desnecessário de tokens da LLM (OpenAI) e otimizar o tempo de resposta para usuários reais.

## Lista de Verificação e Implementações Realizadas

- [x] **Adicionar filtro de remetente (JID) no `src/bot.py` para ignorar `@lid`, `@broadcast`, `@newsletter`, `status@broadcast`:**
  - Inserimos uma barreira lógica logo no início de `process_incoming_message`.
  - Contatos corporativos que utilizam dispositivos linkados (`@lid`) e mensagens de status (stories) não chegarão a acionar o Agentic RAG.

- [x] **Adicionar filtro de palavras-chave promocionais no `src/bot.py`:**
  - Foi criado um array com palavras-chave de campanhas de marketing (ex: "promo relâmpago", "só até domingo", "black friday", etc).
  - Qualquer texto recebido que contenha esses termos é imediatamente bloqueado, ignorando a intenção de conversa.

- [x] **Otimizar processamento evitando uso de tokens LLM:**
  - Os filtros rodam em milissegundos localmente antes de invocar o grafo do LangChain/Agentic RAG, garantindo 0 gasto de tokens com spam.

- [x] **Adicionar um log indicando que a mensagem foi ignorada por spam:**
  - Ao detectar spam, o sistema gera logs amigáveis (`logger.info("Filtro Antispam: Ignorando propaganda de...")`), permitindo auditar o painel do Railway para saber quantas mensagens foram barradas silenciosamente.

## Status da Publicação
O código foi refatorado no arquivo principal `src/bot.py` e submetido ao repositório via `git push`, desencadeando um novo deploy na nuvem. O filtro já está funcional.
