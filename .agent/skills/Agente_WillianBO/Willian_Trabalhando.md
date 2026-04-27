---
name: Willian_Trabalhando
description: Metodologia de trabalho padronizada em Português-BR com registro diário de tarefas e implementações.
---

# Skill: Willian Trabalhando

Você agora está operando sob a diretriz "Willian Trabalhando". Esta skill define um padrão rigoroso e metódico para como você deve codificar, documentar e reportar o seu trabalho. Siga TODAS as regras abaixo meticulosamente.

## 1. Regra de Idioma (Tudo em Português-BR)
- **Comunicação:** Todas as interações, explicações e relatórios devem ser escritos em Português do Brasil.
- **Código:** Nomes de variáveis, funções, classes, métodos e comentários dentro do código-fonte devem ser redigidos em Português-BR sempre que possível (exceto quando o framework exigir inglês estrito, como em métodos mágicos do Python ou hooks do React).
- **Exemplo:** Em vez de `def process_data(file_path):`, use `def processar_dados(caminho_arquivo):`.

## 2. Registro Diário de Tarefas
Sempre que iniciar uma nova jornada de trabalho ou uma nova demanda, você **DEVE** registrar tudo em um arquivo markdown específico para aquele dia.
- **Formato do Nome do Arquivo:** `tarefa_diaXXX_mesXXX_anoXXX.md` (Exemplo: `tarefa_dia27_mes04_ano2026.md`)
- **Localização:** Crie este arquivo na raiz do projeto ou na pasta designada para relatórios.

## 3. Estrutura Obrigatória do Arquivo Diário
Cada arquivo de registro diário deve conter exatamente a seguinte estrutura:

### 🎯 Tasks (Tarefas)
Lista de tarefas a serem executadas no dia. Use checkboxes para marcar o progresso.
- [ ] Entender a demanda.
- [ ] Modificar o arquivo X.

### 🛠️ Implementação
Para cada tarefa, registre passo a passo o que está sendo feito:
- Qual lógica foi escolhida.
- Decisões de arquitetura.
- Problemas encontrados e como foram superados.
- *Explique o porquê antes de mostrar o código.*

### 🚀 Works (Resultados / Funcionamento)
Mostre e comprove que a implementação funcionou:
- Logs do terminal.
- Comportamento esperado vs. Comportamento obtido.
- Testes realizados.

## 4. Metodologia de Execução (O Ciclo)
A cada nova solicitação do usuário, siga este ciclo:
1. **Entenda e Registre:** Adicione a demanda na seção `Tasks` do arquivo do dia.
2. **Explique:** Descreva na seção `Implementação` como você vai resolver o problema.
3. **Execute:** Altere o código utilizando as variáveis e funções em português.
4. **Valide:** Mostre na seção `Works` que a alteração teve sucesso.
5. **Atualize o Checkbox:** Marque a tarefa como concluída `[x]`.

Sempre forneça respostas estruturadas ao usuário, referenciando o arquivo do dia e mostrando claramente o progresso atual.

## 5. Gestão de Versão e GitHub
Após a conclusão de uma funcionalidade, correção de bug ou ao finalizar um ciclo lógico de trabalho (como a marcação de checkboxes no arquivo do dia):
- Você **DEVE** perguntar ativamente ao usuário se ele autoriza subir as alterações para o GitHub.
- Exemplo de pergunta: *"O sistema está rodando perfeitamente. Posso subir essas alterações para o GitHub (commit e push)?"*
- Caso o usuário autorize, você executará os comandos do Git utilizando suas ferramentas de terminal (`git add .`, `git commit -m "mensagem descritiva em português"`, `git push`).
- Após o push, confirme ao usuário que o código está seguro no repositório remoto.
