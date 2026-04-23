# Documentação: Sistema de Memória Dinâmica via WhatsApp (/aprender)

Neste documento, explicamos o funcionamento interno do arquivo `correcoes_whatsapp.md` e como o Agente JOTA gerencia o aprendizado contínuo inserido pelos administradores do condomínio.

## 1. O que é o arquivo `correcoes_whatsapp.md`?

Ele não é apenas um "aviso" ou "log", ele é a **Memória Física do Agente**!
O arquivo `correcoes_whatsapp.md` (localizado dentro das pastas de indexação, ex: `faiss_index_RealParis` ou `faiss_index_JardimdosBuritis`) é o documento oficial base onde as novas informações aprendidas estão sendo armazenadas de forma persistente. Ele cumpre dois papéis simultâneos:

* **Para os administradores e programadores:** É um local super fácil para auditar, ser lido por humanos, ou até mesmo usar um editor de texto para corrigir uma instrução que foi ensinada com erro.
* **Para a Inteligência Artificial:** É uma fonte progressiva de conhecimento que cresce constantemente, servindo como base imutável de fatos para a base de dados vetorial.

## 2. Crescimento Infinito e Segurança dos Dados (Append Mode)

Uma das maiores dúvidas é se existe o risco de **apagar conhecimentos antigos** ao ensinar algo novo. 
**A resposta é não.** A arquitetura do sistema garante que o conhecimento anterior está totalmente blindado contra exclusões.

### Como a gravação é feita?
Quando você usa o recurso de ensinar algo novo via WhatsApp (usando o comando `/aprender`), o código Python executa uma função que abre o arquivo utilizando o modo **"Append"** (Anexar):

```python
# Trecho exato da função de gravação (src/bot.py)
with open(file_path, "a", encoding="utf-8") as f:
    f.write(f"\n\n---\n**CORREÇÃO OU FATO APRENDIDO DIRETAMENTE**: {learning_text}\n")
```

### O que acontece na prática?
O modo `"a"` de abertura de arquivo avisa ao Sistema Operacional que o "ponteiro de escrita" deve ser bloqueado e empurrado obrigatoriamente para a *última linha* do documento.
Dessa forma, toda vez que uma nova correção for feita:

1. O sistema lê o término atual do documento (ex: linha 14).
2. Posiciona o cursor no final.
3. Escreve duas quebras de linha (os "Enters" representados por `\n\n`).
4. Insere a barra separadora `---`.
5. Cola a sua nova instrução.

O novo aprendizado vai aparecer exatamente nas linhas subsequentes (ex: 15 e 16), empurrando o limite do documento para baixo. As linhas já escritas anteriormente (ex: 1 a 13) **ficam intocadas e protegidas**. Esse comportamento se repetirá para todo e qualquer novo aprendizado, seja o 3º ou o 500º inserido. O arquivo apenas crescerá verticalmente.

## 3. A Indexação na Base de Dados (FAISS)

Logo após o registro no arquivo `.md`, o código roda o indexador `build_brain`. O indexador, baseado na biblioteca LangChain, vasculha a pasta da instância localizando os arquivos (inclusive o `correcoes_whatsapp.md`) e convertendo os textos em dados vetoriais (a memória processável da IA).

Por ter os dados guardados fisicamente em um arquivo com salvamento progressivo (`Append`), o sistema garante segurança em casos de:
* **Reboots ou Atualizações do Servidor:** Se a máquina for reiniciada, nada é perdido. 
* **Reindexação Total (`/rebuild`):** Ao fazer uma reconstrução da base a partir do zero, o sistema lerá o `correcoes_whatsapp.md` do início ao fim, restaurando todo o roteiro de aprendizado ensinado desde o princípio da operação do agente até o último comando realizado.

---
*Para ver isso em ação, basta manter o arquivo `.md` aberto em um editor de código (como o VSCode) e enviar um `/aprender` pelo WhatsApp. Em instantes, o novo texto surgirá magicamente na linha de baixo, sem afetar o histórico.*
