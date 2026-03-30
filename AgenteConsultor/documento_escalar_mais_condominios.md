# Plano de Expansão: Escalando o Sistema JOTA para 10 Condomínios

Este documento detalha a estratégia arquitetural e a projeção de custos para expandir o Agente Consultor JOTA para **10 condomínios diferentes** de forma inteligente, otimizando a infraestrutura atual sem multiplicar os custos fixos.

## 1. Otimização de Webhooks (Custo Zero Adicional)
Para atender 10 números de WhatsApp distintos, **não é necessário comprar mais licenças do Ngrok**. Usaremos o **mesmo domínio fixo** vigente (`jota.realparis.ngrok.app`) do seu plano Hobbyist de $10. 

A separação lógica dos fluxos de mensagens será feita mapeando rotas dinâmicas no webhook da sua aplicação Python:
- **Condomínio 1:** `jota.realparis.ngrok.app/webhook/condo1`
- **Condomínio 2:** `jota.realparis.ngrok.app/webhook/condo2`
- **Condomínio 3:** `jota.realparis.ngrok.app/webhook/condo3`
*(e assim por diante até os 10)*

Desta forma, a Evolution API chama a URL correspondente a cada instância, e o Agente JOTA interpreta o *endpoint* genérico para buscar a base de contexto/regras exata daquele condomínio específico.

## 2. Projeção Global de Custos Mensais 

Para essa projeção, consideramos uma operação total combinada de **9.000 mensagens/requisições divididas por todos os 10 condomínios** na OpenAI (ou seja, a soma de todos eles atuando ativamente) alocando todos na infraestrutura atual. *(Sendo a base de cálculo: 5.000 mensagens = ~R$ 160; logo, 9.000 mensagens = ~R$ 288).*

| Serviço | Custo Mensal Total (BRL) | Observação |
|---------|--------------------------|------------|
| **Ngrok (Túnel URL)** | **R$ 56,00** | **Fixo.** Uso otimizado usando as rotas de endpoint (`/webhook/condo...`) debaixo da mesma URL (1 plano Hobby apenas). |
| **Evolution API (VPS)** | **R$ 89,99** | **Fixo.** Assumindo que o servidor atual suporte os logins e *qr codes* das 10 sessões conjuntas. |
| **OpenAI (Inteligência)** | **~R$ 288,00** | **Variável.** 9.000 mensagens no escopo TOTAL DO PROJETO. Esse preço variará de acordo com o peso de mensagens consumidas nos GPT-4o e áudios enviados durante o mês pelos 10 edifícios. |
| **CUSTO TOTAL NO MÊS:** | **~R$ 433,99 / mês** | **Valor total consolidado para manter a máquina dos 10 condomínios ativada o mês todo.** |

*(Nota: Cotação do Dólar utilizada como referência: ~R$ 5,24).*

## 3. Rentabilidade e Custo Unitário (Unit Economics)

O cenário operando de forma global e enxuta tem um custo diluído extremamente lucrativo para *Software as a Service*. Ao abrigar 10 prédios em **~R$ 433,99** como custo efetivo total, o cenário financeiro traduz-se em:

- **Custo Operacional Total: ~R$ 43,40 / mês por condomínio.**

**Vantagens Contábeis:**
1. **Margem de Lucro Aberta:** Se vocẽ precificar cada condomínio entre R$ 200, R$ 500 ou R$ 800 de mensalidade da sua tecnologia, o serviço gera um retorno líquido superior a 90%. 
2. **Crescimento Saudável:** Aumentar para 15 ou 20 condomínios impactará quase inteiramente de forma singular nas mensagens trocadas via API da OpenAI. A única preocupação com o número crescente de instâncias de uma vez só (QR codes de whatsapps em si), será atualizar gradualmente a memória (RAM) do Servidor/VPS de R$ 90 da Evolution API caso algum dia a rede fique lenta ou perca conexão (um plano maior custará cerca de R$ 150-200 — ainda bastante irrisório perto das margens de ganho).