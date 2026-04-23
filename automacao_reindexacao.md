# Entendendo o Ciclo de Aprendizado Automático (Reindexação)

O Agente JOTA possui uma rotina de automação inteligente rodando em plano de fundo ("background") projetada para manter o cérebro da IA sempre atualizado com os documentos do seu Google Drive corporativo na frequência que você desejar.

Nesta documentação, detalhamos como esse coração automático funciona e como administrá-lo de forma técnica, mas prática, diretamente nas variáveis do código.

---

## Como funciona a Lógica

O arquivo encarregado dessa orquestração é o **`AgenteConsultor\src\scheduler.py`**.
Quando a API principal (`main.py`, que repassa ao `webhook.py`) é iniciada, ela desencadeia a função `start_scheduler()`. 

A partir do disparo dessa função, a lógica atua das seguintes formas:

1. **Thread Isolada e Silenciosa:** O sistema aloca uma *Thread* (linha de processamento paralelo) apartada do núcleo de conversas. Isso assegura que se os documentos demorarem para baixar, o envio e recebimento de mensagens do WhatsApp jamais travem.
2. **O Loop de Espera Eficiente:** Em vez de usar cálculos pesados para rastrear o tempo, a rotina de espera monitora a virada do relógio dormindo em fatias de 30 segundos, checando o "alarme", e voltando a dormir. Isso permite que comandos de interruptor do painel façam efeito imediato.
3. **Intervalo Temporizador:** O intervalo padrão preenchido dentro do próprio robô é de **6 horas** (ele extrai o número da variável `REINDEX_INTERVAL_HOURS` ou usa 6). A cada 6h esse alarme toca.
4. **Execução e Blindagem contra Quedas:** Quando chega a hora (ex: 6h), o agendador chama e lança de forma oculta um script próprio de trabalho forçado chamado `scripts\reindex_instance.py`. Esse arquivo varre todos os condomínios ("instâncias"). Ao usar um subprocesso isolado, a arquitetura cria uma "blindagem": se o download do Drive falhar, se a API da OpenAI cair, ou se der pico de RAM, só esse isolamento recua (falha tratada), enquanto seu bot do Zap continua robusto de pé ininterruptamente.

---

##  Como Controlar a Ativação via Código (True / False)

Na cabeça do arquivo `scheduler.py` (linha 17), existem os estados globais tipados e pré-moldados. Você tem controle central e direto por eles sem precisar esbarrar nas lógicas profundas.

```python
# ── Estado global (variáveis tipadas — evita erro de Pyre2 com dict[str, Any]) ─
_enabled:        bool           = False # Alterne aqui
_interval_hours: float          = float(os.environ.get("REINDEX_INTERVAL_HOURS", "6"))
```

### Deixando Desligado e Preparado (`False`)
Ao editar e salvar `_enabled` como `False` (como aplicamos agora), a rotina entra em processo dormente.
Ela até existirá paralelamente, verificando a hora, mas quando chegar o gatilho da execução do conhecimento a lógica vai dizer: *"Espera, estou marcado como desligado"*, ele irá interromper o processo pesado antes de acionar a OpenAI e voltar ao "modo soneca". Não gasta internet, nem processamento, nem custos da OpenAI. 

### Reativando a Automação Rápida (`True`)
Quer que ele volte a ler o Drive automaticamente de madrugada (intervalos fixos)? Basta ir no `scheduler.py`, mudar a variável da linha 17 de volta para `True` e salvar.
Todo o motor blindado continuará preparado para você, reinserido na rotina diária sem grandes manutenções no código puro de RAG.

> **Dica:**
> Caso você passe a querer que esse agendador, quando em situação de `True`, rode a cada **12 horas** ou a cada **24 horas**, você não precisa quebrar a cabeça mudando a lógica. Basta adicionar uma linha dentro do seu arquivo **`.env`** escrito `REINDEX_INTERVAL_HOURS=24` ou alterar dentro de : `_interval_hours: float = float(os.environ.get("REINDEX_INTERVAL_HOURS", "6"))`. O arquivo lerá o seu ambiente antes de aplicar o padrão!
