# Tarefa 6: Filtros Antispam e Separação de Prompts (Concluída)

Esta documentação detalha as implementações técnicas finalizadas na Tarefa 6, que abrangeram a otimização de custos da LLM e a melhoria da arquitetura de múltiplos "cérebros" (instâncias) no Painel Administrativo.

---

## 1. Filtro Antispam (Economia de Tokens)

**Objetivo:** Evitar que o bot processe e responda a mensagens de canais de transmissão e propagandas indesejadas, reduzindo o custo na OpenAI e tempo de processamento.

- [x] **Adicionar filtro de remetente (JID) no `src/bot.py` para ignorar `@lid`, `@broadcast`, `@newsletter`, `status@broadcast`:**
  - Contatos corporativos que utilizam dispositivos linkados e mensagens de status (stories) são bloqueados logo na entrada.
- [x] **Adicionar filtro de palavras-chave promocionais:**
  - Arrays com palavras-chave (ex: "promo relâmpago", "black friday") barram a intenção de conversa antes de acionar o LangGraph.
- [x] **Otimizar processamento:**
  - O filtro ocorre localmente em milissegundos. Zero gasto com Agentic RAG para SPAM.
- [x] **Adicionar Logs:**
  - Sistema exibe `Filtro Antispam: Ignorando propaganda...` no terminal/Dashboard.

---

## 2. Separação de Prompts (Global vs Instância) na Interface

**Objetivo:** Permitir que o administrador edite os prompts "Molde" (Globais) que servem de base para novas contas, e os prompts "Customizados" que sobrescrevem o comportamento apenas para a instância selecionada (ex: Jardim dos Buritis).

- [x] **Ajuste na Lógica de Leitura (`src/api/dashboard_api.py`):**
  - O backend agora diferencia o escopo lendo os arquivos base da pasta genérica `Prompt/` e os arquivos isolados da pasta `Prompt_NomeDaInstancia/`.
- [x] **Fallback Inteligente (Herança):**
  - Os prompts por instância começam vazios na interface.
  - Se um prompt específico estiver vazio, o JOTA compreende automaticamente que deve herdar e usar o texto do Template Global.
- [x] **Interface Aprimorada (`src/ui/index.html`):**
  - A aba **"Prompt & IA"** ganhou botões de alternância: `🌐 Templates Globais` e `👤 Prompts Específicos (Instância)`.
  - Ao editar um prompt de Instância, ele ganha uma marcação visual em verde `(Customizado)`, indicando que aquela conta tem uma regra sobreposta ao Global.
- [x] **Gestão de Cache em Tempo Real:**
  - Salvar um prompt (seja global ou instância) dispara o comando `invalidate_prompt_cache()`, fazendo com que a nova regra entre em vigor na exata próxima mensagem de WhatsApp, sem necessidade de reiniciar o sistema no Railway.

---
**Status:** Todas as implementações desta etapa foram testadas, enviadas (via `git push`) e já estão processadas e operacionais no Railway.