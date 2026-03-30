# Documentação de Chaves, Acessos e Custos — Agente Consultor JOTA

Este documento consolida todas as chaves de API, acessos e custos dos serviços utilizados pelo **Agente Consultor JOTA** via WhatsApp.

---

## Seção 1: Chaves e Acessos da Evolution API

### 1.1 Chave Mestra (Global Admin)
Esta chave possui permissões administrativas sobre o servidor Evolution API, permitindo listar, criar e deletar instâncias que chaves comuns não conseguem acessar.

- **Chave**: `fdc88d22564d67156a067e79762f585f`
- **Uso**: Utilizada para listar todas as instâncias do servidor e recriar a instância `Jota_Real_Paris` após a chave original retornar erros 401 (Não Autorizado) e 404 (Não Encontrado).

> **Guarde com segurança!** Esta chave dá acesso total ao servidor da Evolution API.

---

### 1.2 Chave de Instância (Original — Inválida)
Esta era a chave configurada inicialmente no arquivo `.env`.

- **Chave**: `D01DAD04BD7A-4FB7-8022-420799CF5141`
- **Status**: Inválida — vinculada à instância antiga que entrou em conflito (`device_removed`).

---

### 1.3 Chave de Instância (Atual — Em Uso)
Gerada após a recriação da instância. É a chave operacional atual.

- **Chave**: `528BD1D9-C717-4AE6-BB42-28E058A1036D`
- **Status**: Ativa
- **Instância**: `Jota_Real_Paris`
- **Configurada em**: arquivo `.env` → variável `EVOLUTION_API_KEY`

---

### 1.4 Endpoints da Evolution API

| Recurso | URL |
|---------|-----|
| API Base | `https://api.expertautomacoes.com.br` |
| Painel Gerenciador | `http://api.expertautomacoes.com.br/manager/` |

---

## Seção 2: Outras Chaves do Sistema

| Serviço | Variável no `.env` | Descrição |
|---------|-------------------|-----------|
| OpenAI | `OPENAI_API_KEY` | Chave de acesso aos modelos GPT, TTS e Embeddings |
| Google Drive | `GOOGLE_APPLICATION_CREDENTIALS` | Arquivo `credentials.json` para acesso à pasta de documentos |
| Ngrok | `NGROK_AUTHTOKEN` | Token de autenticação do túnel público |
| Webhook | `WEBHOOK_URL` | `https://jota.realparis.ngrok.app/webhook` |

---

## Seção 3: Serviços Pagos e Custos

### 3.1 OpenAI API *(Principal — Pago por uso)*

> A OpenAI cobra por **tokens consumidos**. O custo depende do volume de mensagens trocadas por mês.

| Recurso Utilizado | Modelo | Custo (USD) | Custo (BRL ~R$5,24) |
|-------------------|--------|-------------|----------------------|
| Respostas da IA (Chat) | `gpt-4o` | $2,50 entrada · $10,00 saída / 1M tokens | R$13,10 entrada · R$52,40 saída / 1M tokens |
| Voz (Text-to-Speech) | `tts-1` (configurado) | $15,00 / 1M caracteres | R$78,60 / 1M caracteres |
| Indexação de Documentos | `text-embedding-3-small` | $0,02 / 1M tokens | R$0,10 / 1M tokens |

- **Plataforma**: [platform.openai.com](https://platform.openai.com)
- **Modelo de cobrança**: Pré-pago (créditos adicionados manualmente)
- **Estimativa de gasto mensal**: Para uso moderado (~5000 mensagens/mês), espera-se **menos de R$160/mês** (~$30 USD).

---

### 3.2 Ngrok *(Túnel Público com Domínio Fixo — Pago)*

> Necessário para manter o domínio fixo `jota.realparis.ngrok.app` — sem ele, o webhook muda a cada reinício.

| Plano | Preço (USD) | Preço (BRL ~R$5,24) | Inclui |
|-------|-------------|----------------------|--------|
| **Hobbyist** | $8/mês (anual) · $10/mês (mensal) | **R$42/mês** (anual) · **R$52/mês** (mensal) | Domínio Ngrok fixo + $10 crédito de uso |
| Pay-as-you-go | A partir de $20/mês | A partir de R$105/mês | Domínio próprio (BYOD), 744h incluídas |

- **Plano atual estimado**: **Hobbyist** (~R$42 a R$52/mês)
- **Plataforma**: [ngrok.com](https://ngrok.com)

---

### 3.3 Evolution API — Hospedagem *(expertautomacoes.com.br)*

> A Evolution API é open source, mas está hospedada em servidor gerenciado pela **Expert Automações**.

- **Endpoint em uso**: `https://api.expertautomacoes.com.br`
- **Custo do servidor**: Verificar diretamente com o provedor (planos VPS variam entre **R$ 89,99/mês** no mercado, dependendo do provedor)
- **Nota**: A Expert Automações gerencia o servidor — não é necessário configurar infraestrutura própria.

---

## Resumo de Custos Mensais Reais

| Serviço | Custo em USD | Custo em BRL (c/ IPI) | Observação |
|---------|-------------|----------------------|------------|
| OpenAI API | ~$30/mês | ~R$160/mês | Valor variável — depende do volume de mensagens |
| Ngrok (domínio fixo — Hobbyist) | $10/mês | ~R$56/mês | Inclui IPI |
| Evolution API (expertautomacoes) | — | R$89,99/mês | Hospedagem gerenciada, inclui IPI |


> Cotação de referência: **R$ 5,24/USD** (09/03/2026).
> O maior custo variável é a **OpenAI API** — aumenta proporcionalmente ao número de mensagens respondidas pelo bot por mês.

**TOTAL GASTO MENSAL COM APIs: R$ 305,99 / mês** (~$40 USD)
- OpenAI: R$160,00 · Ngrok: R$56,00 · Evolution API: R$89,99

---

## Histórico de Operação

O problema de desconexão foi resolvido pelo seguinte fluxo:
1. Identificação da **Chave Mestra** em arquivo de backup local.
2. Limpeza da instância "zumbi" usando a Chave Mestra.
3. Criação de uma nova instância limpa (`Jota_Real_Paris`).
4. Extração do novo Token (Seção 1.3) e atualização do `.env`.
5. Reinicialização do bot para liberar acesso ao novo QR Code.
