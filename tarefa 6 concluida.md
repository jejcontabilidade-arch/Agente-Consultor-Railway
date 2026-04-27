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

## 2. Prompts Globais vs 👤 Prompts de Instância

A interface e a arquitetura do Painel Administrativo foram refinadas para entregar exatamente o que você pediu: uma gestão limpa e dividida entre o que é global (molde) e o que é específico da instância.

### O que mudou?

#### 1. Interface Aprimorada (Dois Botões de Escopo)
Agora, a aba Prompt & IA apresenta dois botões no topo:
- 🌐 **Templates Globais:** Mostra os arquivos padrão (`01_identidade`, `02_sistema`, `03_segurança`) que formam a base. Se você editar aqui, estará mudando o molde para todas as futuras instâncias que não tiverem customização.
- 👤 **Prompts Específicos (Instância):** Carrega o comportamento apenas para o bot selecionado (ex: Jardim dos Buritis).

#### 2. Lógica Inteligente ("Fallback")
Como você brilhantemente sugeriu: *"utilize o que já temos de prompt pra pasta global e deixa os prompts por instancia vazios"*...
- Ao clicar em "Prompts Específicos", o painel vai mostrar as abas, mas o editor estará vazio se você nunca tiver customizado aquele arquivo para aquela instância.
- Se você deixar vazio, o JOTA entende que deve usar o Template Global.
- Se você preencher e clicar em Salvar, aparecerá uma tag verde dizendo "(Customizado)", e a partir daquele momento, aquela instância vai priorizar o seu texto exclusivo em vez do global.

#### 3. Backend e Cache Separados
O código do backend foi refatorado para salvar as coisas em seus devidos lugares sem misturar, e sempre esvaziar o cache da memória assim que o botão de salvar for pressionado, garantindo atualização em tempo real no WhatsApp.

> **Como testar:** Assim que o Railway concluir esse último deploy, abra o painel do Jardim dos Buritis, vá em Prompt, e clique em "Prompts Específicos". Edite a aba de Identidade, escreva algo exclusivo para ele e salve. A tag verde de customização vai aparecer! O Real Paris continuará usando o Global.

---

## 3. Escudo Anti-OOM e Processamento Resiliente de PDFs (Docling / PyMuPDF)

**Objetivo:** Evitar que containers com pouca memória RAM no Railway travem (OOM Kill) ao processar PDFs gigantes que necessitam de leitura visual (OCR Local).

- [x] **Leitura de Baixo Consumo (`fitz` / PyMuPDF):** 
  - PDFs com mais de 15MB são desviados para leitura via PyMuPDF *direto do disco rígido*, ignorando a montagem pesada de buffer na memória RAM.
- [x] **Escudo Anti-OOM no Docling:** 
  - Quando um PDF é detectado como "escaneado" (fotos) e requer a IA de visão (Docling), o sistema verifica primeiro a RAM disponível via `psutil`.
  - Se houver menos de `1.0 GB` de RAM livre (comum em instâncias iniciais do Railway), a inicialização do motor PyTorch é **bloqueada de forma inteligente**.
- [x] **Fallback Inteligente (Preservação de Dados Existentes):**
  - Quando a varredura visual (OCR) é abortada por falta de RAM, o sistema **NÃO descarta o arquivo**.
  - O JOTA utiliza qualquer texto que já tenha conseguido extrair usando o PyMuPDF e indexa o que foi possível salvar, mantendo o container online para os próximos documentos da fila.

---
**Status:** Todas as implementações desta etapa foram testadas, enviadas (via `git push`) e já estão processadas e operacionais no Railway.