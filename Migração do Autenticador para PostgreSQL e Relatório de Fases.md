# Migração do Autenticador para PostgreSQL e Relatório de Fases

O objetivo deste plano é garantir que **todas as senhas e usuários cadastrados pelo painel** não sejam apagados durante as atualizações do servidor na Railway, migrando o sistema de autenticação (que atualmente usa um banco SQLite temporário) para o mesmo banco robusto em PostgreSQL que as conversas já usam. Além disso, criaremos o relatório consolidado de tudo o que foi feito até aqui.

## Proposed Changes

### Banco de Dados Central (db_core.py)
Adição da tabela de usuários do painel no banco de dados principal.

#### [MODIFY] [db_core.py](file:///c:/Users/jejco/Desktop/Agente%20Consultor%20Railway/AgenteConsultor/src/db_core.py)
- Criar a classe `PanelUserModel` com as colunas `id`, `username`, `hashed_password`, `role` e `created_at`.
- Isso fará com que o PostgreSQL crie automaticamente a tabela `panel_users` no servidor.

### Gerenciador de Autenticação (auth_manager.py)
Adequação do código que verifica e salva senhas para parar de usar SQLite e passar a usar o PostgreSQL.

#### [MODIFY] [auth_manager.py](file:///c:/Users/jejco/Desktop/Agente%20Consultor%20Railway/AgenteConsultor/src/auth/auth_manager.py)
- Remover as importações e funções do `sqlite3`.
- Importar a `SessionLocal` e o `PanelUserModel` do `db_core`.
- Refatorar as funções `verify_user`, `list_users`, `add_guest`, `remove_guest` e `change_password` para consultar e modificar o PostgreSQL através do SQLAlchemy.
- Manter a regra que garante que `jejcontabilidade@gmail.com` e sua respectiva senha sempre existam como mestre principal no momento em que o servidor liga.

### Relatório de Evolução
Criação do relatório completo que você pediu no formato Markdown.

#### [NEW] [relatorio_fases.md](file:///c:/Users/jejco/Desktop/Agente%20Consultor%20Railway/relatorio_fases.md)
- O relatório conterá um resumo executivo de todas as fases implementadas, a troca da infraestrutura local (FAISS/SQLite) para a Nuvem (Pinecone/PostgreSQL) e a conclusão da arquitetura multi-agente (Fase 3).

## Verification Plan

- Após o deploy na Railway, vamos criar um usuário teste pela interface do painel.
- Em seguida, iremos reiniciar o container na Railway de propósito.
- Por fim, tentaremos fazer login com o usuário teste. Se funcionar, comprovaremos que o PostgreSQL salvou os dados com sucesso de forma definitiva.
