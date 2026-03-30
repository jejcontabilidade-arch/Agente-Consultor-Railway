# Chat History Manager - README

Sistema CRUD profissional para gerenciar o banco de dados `chat_history.db` do bot WhatsApp.

## 🚀 Início Rápido

```bash
streamlit run crud_sqlite_streamlit.py
```

Acesse: `http://localhost:8501`

## ✨ Funcionalidades

- 📊 **Dashboard** - Estatísticas e gráficos interativos
- ✏️ **Editor** - CRUD completo com backup automático
- 💬 **Conversas** - Visualizador estilo chat
- 💾 **Backups** - Gerenciamento de backups
- 🔒 **Modo Read-Only** - Segurança máxima

## 📁 Arquivos

- `crud_sqlite_streamlit.py` - Interface principal
- `crud_utils.py` - Funções auxiliares

## 🔒 Segurança

- ✅ Backup automático antes de UPDATE/DELETE
- ✅ Modo Read-Only para análises
- ✅ Validação de integridade
- ✅ Não interfere no bot em execução

## 📚 Documentação

Veja o [Guia de Uso Completo](guia_de_uso.md) para todas as instruções.

## 🎯 Use Com Segurança

1. Ative **Modo Read-Only** para análises
2. Desative apenas para edições
3. Backups são criados automaticamente
4. Bot continua funcionando normalmente
