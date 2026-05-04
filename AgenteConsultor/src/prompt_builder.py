"""
prompt_builder.py — Constrói o system prompt fixo do JOTA de forma cacheada.

Lê apenas os arquivos essenciais (identidade + sistema + segurança) uma única
vez na inicialização. Os arquivos de exemplos e refinamento são agora indexados
no FAISS e recuperados somente quando relevantes.
"""
import os
import time
from functools import lru_cache

_BASE_PROMPT_DIR = os.path.join(os.path.dirname(__file__), "..", "Prompt")

def _get_prompt_dir(instance_id: str) -> str:
    from src.instances_db import get_instance_by_id
    import re
    try:
        inst = get_instance_by_id(int(instance_id))
        if inst and inst.get("name"):
            name = re.sub(r'[^a-zA-Z0-9]', '', inst["name"])
            custom_dir = os.path.join(os.path.dirname(__file__), "..", f"Prompt_{name}")
            if os.path.exists(custom_dir):
                return custom_dir
            # Create the custom dir if it doesn't exist so they can put files there
            os.makedirs(custom_dir, exist_ok=True)
            return custom_dir
    except Exception:
        pass
    return _BASE_PROMPT_DIR

# Arquivos que compõem o system prompt fixo (leves: ~21KB total / ~5K tokens)
_SYSTEM_FILES = [
    "01_identidade",
    "02_sistema",
    "03_segurança",
]

def _read_md(name: str, instance_id: str) -> str:
    """Lê um arquivo .md da pasta Prompt, escapa chaves para uso em PromptTemplate."""
    prompt_dir = _get_prompt_dir(instance_id)
    path = os.path.join(prompt_dir, f"{name}.md")
    if not os.path.exists(path):
        # Fallback to default Prompt if missing in custom folder
        path = os.path.join(_BASE_PROMPT_DIR, f"{name}.md")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().replace("{", "{{").replace("}", "}}")
    except FileNotFoundError:
        return ""


_PROMPT_CACHE = {"content": None, "ts": 0.0}
_PROMPT_TTL = 1800  # 30 minutos


def invalidate_prompt_cache():
    """Invalida o cache do prompt. Chamar quando um arquivo .md de prompt for editado."""
    global _PROMPT_CACHE
    _PROMPT_CACHE = {"content": None, "ts": 0.0}
    print("[Prompt] Cache invalidado. Ser\u00e1 recarregado na pr\u00f3xima mensagem.")


def build_system_prompt(instance_id: str) -> str:
    """Retorna o system prompt fixo do JOTA (cache com TTL de 30 min).

    BUG 14 fix: lru_cache não invalidava quando prompt era editado pelo painel.
    Agora usa cache por tempo, e invalidate_prompt_cache() pode forçar recarga.
    """
    now = time.time()
    # Cache key por instance_id
    cache_key = f"content_{instance_id}"
    ts_key = f"ts_{instance_id}"
    
    if _PROMPT_CACHE.get(cache_key) is not None and (now - _PROMPT_CACHE.get(ts_key, 0.0)) < _PROMPT_TTL:
        return _PROMPT_CACHE[cache_key]
        
    partes = [_read_md(name, instance_id) for name in _SYSTEM_FILES]
    content = "\n\n".join(p for p in partes if p)

    # Adiciona as regras críticas de resposta (compactas)
    regras = (
        "\n\n---\nREGRAS CRÍTICAS DE RESPOSTA:\n"
        "1. Responda SEMPRE com base nos documentos do contexto abaixo. "
        "Se a informação estiver lá, traga na íntegra com detalhes.\n"
        "2. Se não encontrar a informação exata no contexto fornecido, você NUNCA deve tentar adivinhar ou usar conhecimentos externos. Diga estritamente: 'Ainda não possuo essa informação.' e pare por aí.\n"
        "3. Use bullet points para facilitar a leitura no WhatsApp.\n"
        "4. Máximo de 1500 caracteres. Para comparações ou listas completas, pode usar mais.\n"
        "5. Cite a fonte (nome do documento) quando trouxer dados específicos.\n"
        "6. IMPORTANTE: Se o contexto recuperado contiver a tag '**CORREÇÃO OU FATO APRENDIDO DIRETAMENTE**', isso é uma instrução soberana. Ela SEMPRE anula e substitui qualquer informação contrária presente no histórico de conversa ou em documentos.\n"
    )
    result = content + regras
    _PROMPT_CACHE[cache_key] = result
    _PROMPT_CACHE[ts_key] = time.time()
    return result


def build_full_template(instance_id: str) -> str:
    """
    Monta o template completo do PromptTemplate do LangChain.
    Variáveis: {context}, {query}, {chat_history}, {user_name}
    """
    system = build_system_prompt(instance_id)
    return (
        system
        + "\n\nUSUÁRIO: {user_name}\n\n"
        + "HISTÓRICO RECENTE:\n{chat_history}\n\n"
        + "CONTEXTO DOS DOCUMENTOS:\n{context}\n\n"
        + "PERGUNTA: {query}\n\n"
        + "RESPOSTA DO JOTA:"
    )
