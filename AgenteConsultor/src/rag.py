import os
import json
import threading
import asyncio
import shutil
import time
from typing import Dict, List, Tuple, Optional

# Controle anti-colisão (Mutex) para salvar/carregar FAISS na mesma instância
_faiss_locks = {}

def get_instance_lock(instance_id: str) -> threading.Lock:
    if instance_id not in _faiss_locks:
        _faiss_locks[instance_id] = threading.Lock()
    return _faiss_locks[instance_id]

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_pinecone import PineconeVectorStore
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain.schema import Document
from langchain.prompts import PromptTemplate
from langchain.chains import LLMChain

from cachetools import LRUCache

# ── Locks por instância para leitura/gravação de disco segura ──
_instance_locks: Dict[str, threading.Lock] = {}

def _get_io_lock(instance_id: str) -> threading.Lock:
    if instance_id not in _instance_locks:
        _instance_locks[instance_id] = threading.Lock()
    return _instance_locks[instance_id]

# ── Singletons em memória (evitam recarregar do disco a cada mensagem) ──
_vs_cache = LRUCache(maxsize=10)
_chain_cache = LRUCache(maxsize=10)
_bm25_cache = LRUCache(maxsize=10)  # BM25 index em memória
_compressor_cache = LRUCache(maxsize=10)  # LLMChainFilter para Context Compression

def invalidate_cache(instance_id: str = None):
    """Força recarga do vectorstore e chain após rebuild."""
    global _vs_cache, _chain_cache, _bm25_cache, _compressor_cache
    if instance_id:
        _vs_cache.pop(instance_id, None)
        _chain_cache.pop(instance_id, None)
        _bm25_cache.pop(instance_id, None)
        _compressor_cache.pop(instance_id, None)
    else:
        _vs_cache.clear()
        _chain_cache.clear()
        _bm25_cache.clear()
        _compressor_cache.clear()

from src.config import (
    OPENAI_API_KEY,
    CHUNK_SIZE,
    CHUNK_OVERLAP,
    MAX_CHUNK_CHARS,
    EMBED_BATCH_SIZE,
    VECTOR_STORE_PATH,
    INDEX_META_FILENAME
)
from src.drive_loader import load_documents_from_drive, clear_ocr_failed_cache
from src.knowledge_indexer import load_behavior_documents
from src.prompt_builder import build_full_template


def get_vector_store_path(instance_id: str) -> str:
    from src.instances_db import get_instance_by_id
    import re
    try:
        inst = get_instance_by_id(int(instance_id))
        if inst and inst.get("name"):
            name = re.sub(r'[^a-zA-Z0-9]', '', inst["name"])
            return f"faiss_index_{name}"
    except Exception:
        pass
    return f"faiss_index_{instance_id}"

# ─────────────────────────────────────────────
# Utilidades de indexação
# ─────────────────────────────────────────────

def load_local_knowledge(instance_id: str) -> List[Document]:
    """Carrega arquivos .json e .md locais da pasta faiss_index e subpastas para o RAG.
    
    Inclui automaticamente:
    - faiss_index/*.json e faiss_index/*.md  (conhecimento geral)
    - faiss_index/financial_memories/*.md    (memórias financeiras geradas por generate_financial_memories.py)
    - Qualquer outra subpasta com .md ou .json
    """
    docs = []
    local_dir = get_vector_store_path(instance_id)
    if not os.path.exists(local_dir):
        return []

    # Coleta arquivos de forma recursiva (raiz + subpastas)
    for root, dirs, files in os.walk(local_dir):
        # Ignora arquivos ocultos e o diretório FAISS binário (index.faiss, index.pkl)
        dirs[:] = [d for d in dirs if not d.startswith(".")]

        for filename in files:
            path = os.path.join(root, filename)
            rel_path = os.path.relpath(path, local_dir)  # caminho relativo para o label

            if filename.endswith(".json") and filename != INDEX_META_FILENAME and not filename.startswith("_"):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        
                        # Parsing inteligente das chaves de QA e finanças (com contexto de data)
                        periodo = ""
                        if isinstance(data, dict):
                            if "metadata" in data and "period" in data["metadata"]:
                                periodo = data["metadata"]["period"]
                            elif "contexto" in data and "periodo_referencia" in data["contexto"]:
                                periodo = data["contexto"]["periodo_referencia"]
                        
                        prefix = f"({periodo}) " if periodo else ""
                        linhas = [f"DADOS LOCAIS DO ARQUIVO: {rel_path}"]
                        
                        has_qa = False
                        if isinstance(data, dict):
                            for qa_key in ["rag_questions", "perguntas_e_respostas", "perguntas_e_respostas_financeiras", "qa_pairs"]:
                                if qa_key in data and isinstance(data[qa_key], list):
                                    has_qa = True
                                    linhas.append(f"\n## PERGUNTAS E RESPOSTAS {prefix}\n")
                                    for qa in data[qa_key]:
                                        q = qa.get("q", qa.get("pergunta", qa.get("question", "")))
                                        a = qa.get("a", qa.get("resposta", qa.get("answer", "")))
                                        linhas.append(f"P: {prefix}{q}\nR: {a}\n")

                            if has_qa:
                                if "summary" in data:
                                    linhas.append(f"\n## RESUMO ({periodo})\n{json.dumps(data['summary'], indent=2, ensure_ascii=False)}")
                                if "revenues" in data:
                                    linhas.append(f"\n## RECEITAS ({periodo})\n{json.dumps(data['revenues'], indent=2, ensure_ascii=False)}")
                                if "expenses" in data:
                                    linhas.append(f"\n## DESPESAS ({periodo})\n{json.dumps(data['expenses'], indent=2, ensure_ascii=False)}")
                                content = "\n".join(linhas)
                            else:
                                content = f"DADOS LOCAIS DO ARQUIVO {rel_path}:\n{json.dumps(data, indent=2, ensure_ascii=False)}"
                        else:
                            content = f"DADOS LOCAIS DO ARQUIVO {rel_path}:\n{json.dumps(data, indent=2, ensure_ascii=False)}"

                        docs.append(Document(
                            page_content=content,
                            metadata={"source": rel_path, "id": f"local_{rel_path}", "type": "memoria_financeira" if has_qa else "conhecimento_local"}
                        ))
                        print(f"[LocalKnowledge] JSON: {rel_path}")
                except Exception as e:
                    print(f"[LocalKnowledge] Erro JSON {rel_path}: {e}")

            elif filename.endswith(".md") and not filename.startswith("_"):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        content = f.read()
                    if len(content.strip()) < 20:
                        continue  # ignora arquivos vazios/inúteis

                    # Identifica se é financeiro
                    palavras_fin = ["finan", "razao", "balan", "extrato", "recibo", "nota", "despesa", "receita", "custo", "pagamento"]
                    is_financial = any(p in filename.lower() for p in palavras_fin)
                    doc_type = "memoria_financeira" if ("financial_memories" in root or is_financial) else "conhecimento_local"

                    docs.append(Document(
                        page_content=content,
                        metadata={"source": rel_path, "id": f"local_{rel_path}", "type": doc_type}
                    ))
                    print(f"[LocalKnowledge] MD: {rel_path} ({len(content):,} chars)")
                except Exception as e:
                    print(f"[LocalKnowledge] Erro MD {rel_path}: {e}")

    if docs:
        print(f"[LocalKnowledge] Total: {len(docs)} documentos em arquivos locais carregados")
        
    # --- BUSCAR CONHECIMENTO MANUAL DO BANCO DE DADOS (12-Factor) ---
    from src.db_core import SessionLocal, ManualKnowledgeModel
    db = SessionLocal()
    try:
        db_records = db.query(ManualKnowledgeModel).filter(ManualKnowledgeModel.instance_id == str(instance_id)).all()
        for r in db_records:
            docs.append(Document(
                page_content=r.content,
                metadata={"source": r.source or "db_manual", "id": f"db_manual_{r.id}", "type": r.type or "conhecimento_local"}
            ))
        if db_records:
            print(f"[LocalKnowledge] {len(db_records)} registros manuais carregados do Banco de Dados")
    except Exception as e:
        print(f"[LocalKnowledge] Erro ao carregar do DB: {e}")
    finally:
        db.close()
        
    return docs


def _meta_path(instance_id: str) -> str:
    return os.path.join(get_vector_store_path(instance_id), INDEX_META_FILENAME)


def _carregar_meta(instance_id: str) -> Dict[str, Dict]:
    from src.db_core import SessionLocal, KnowledgeMetaModel
    meta = {}
    db = SessionLocal()
    try:
        records = db.query(KnowledgeMetaModel).filter(KnowledgeMetaModel.instance_id == str(instance_id)).all()
        for r in records:
            meta[r.file_id] = {
                "modifiedTime": r.modified_time,
                "source": r.source,
                "type": r.type
            }
    except Exception as e:
        print(f"Erro ao carregar meta do DB: {e}")
    finally:
        db.close()
    return meta


def _salvar_meta(instance_id: str, meta: Dict[str, Dict]) -> None:
    from src.db_core import SessionLocal, KnowledgeMetaModel
    db = SessionLocal()
    try:
        # Para salvar todo o meta, deletamos os antigos do instance_id e reinserimos (ou upsert)
        db.query(KnowledgeMetaModel).filter(KnowledgeMetaModel.instance_id == str(instance_id)).delete()
        for fid, data in meta.items():
            novo = KnowledgeMetaModel(
                instance_id=str(instance_id),
                file_id=fid,
                source=data.get("source"),
                modified_time=data.get("modifiedTime"),
                type=data.get("type", "drive")
            )
            db.add(novo)
        db.commit()
    except Exception as e:
        print(f"Erro ao salvar meta no DB: {e}")
        db.rollback()
    finally:
        db.close()

def _deletar_meta(instance_id: str, file_id: str) -> None:
    from src.db_core import SessionLocal, KnowledgeMetaModel
    db = SessionLocal()
    try:
        db.query(KnowledgeMetaModel).filter(
            KnowledgeMetaModel.instance_id == str(instance_id),
            KnowledgeMetaModel.file_id == file_id
        ).delete()
        db.commit()
    except Exception as e:
        print(f"Erro ao deletar meta do DB: {e}")
        db.rollback()
    finally:
        db.close()


def _cortar_documento(doc: Document, max_chars: int) -> List[Document]:
    texto = doc.page_content or ""
    if len(texto) <= max_chars:
        return [doc]
    partes = []
    for i in range(0, len(texto), max_chars):
        chunk = texto[i:i + max_chars]
        partes.append(Document(page_content=chunk, metadata=dict(doc.metadata)))
    return partes


def _split_em_chunks(docs: List[Document]) -> List[Document]:
    docs_cortados: List[Document] = []
    for d in docs:
        docs_cortados.extend(_cortar_documento(d, MAX_CHUNK_CHARS))

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP
    )
    chunks = splitter.split_documents(docs_cortados)

    chunks_seguro: List[Document] = []
    for ch in chunks:
        if len(ch.page_content) <= MAX_CHUNK_CHARS:
            chunks_seguro.append(ch)
        else:
            chunks_seguro.extend(_cortar_documento(ch, MAX_CHUNK_CHARS))

    return chunks_seguro


def _get_embeddings():
    """Usa a API da OpenAI para embeddings, liberando ~500MB de RAM do servidor.
    Utiliza text-embedding-3-small forçado em 768 dimensões para compatibilidade com o Pinecone.
    """
    from langchain_openai import OpenAIEmbeddings
    return OpenAIEmbeddings(
        model="text-embedding-3-small",
        dimensions=768,
        openai_api_key=OPENAI_API_KEY,
        chunk_size=100
    )


def _carregar_vectorstore(instance_id: str):
    import os
    global _vs_cache
    if instance_id in _vs_cache:
        return _vs_cache[instance_id]
    embeddings = _get_embeddings()
    index_name = os.getenv('PINECONE_INDEX_NAME', 'jota-rag')
    try:
        vs = PineconeVectorStore.from_existing_index(
            index_name=index_name,
            embedding=embeddings,
            namespace=str(instance_id)
        )
        _vs_cache[instance_id] = vs
        return vs
    except Exception as e:
        print(f'[Pinecone] Erro ao carregar vectorstore: {e}')
        return None
    return None


def _salvar_vectorstore(instance_id: str, vs) -> None:
    global _vs_cache
    _vs_cache[instance_id] = vs


# ─────────────────────────────────────────────
# Build Brain (com documentos de comportamento)
# ─────────────────────────────────────────────

def build_brain(instance_id: str, rebuild: bool = False) -> Tuple[any, Dict]:
    """
    Constrói/atualiza o índice FAISS.
    Inclui documentos do Drive + locais + comportamento (exemplos e refinamento).
    """
    # Embeddings gratuitos e locais — sem custo de API
    # Modelo multilingual com suporte nativo ao português (BR e PT)
    # Download único de ~420MB, depois funciona 100% offline
    embeddings = _get_embeddings()  # Reutiliza a função centralizada de embeddings
    print(f"[RAG | {instance_id}] Embeddings inicializados")
    meta = _carregar_meta(instance_id)

    # Em rebuild: limpa o cache de falhas ANTES de carregar os documentos
    # para que PDFs que falharam anteriormente sejam re-tentados via OCR
    if rebuild:
        clear_ocr_failed_cache(instance_id)

    # Fontes de documentos
    docs_drive = load_documents_from_drive(instance_id) # Lê agora da própria pasta da instância no Drive Config
    docs_locais = load_local_knowledge(instance_id)
    docs_comportamento = load_behavior_documents(instance_id)   # ← exemplos.md + refinamento.md

    docs = docs_drive + docs_locais
    all_docs = docs + docs_comportamento

    if not all_docs:
        print("Nenhum documento encontrado.")
        return None, meta

    # Estado do Drive para controle incremental
    drive_state = {}
    for d in docs:
        fid = d.metadata.get("id")
        mtime = d.metadata.get("modifiedTime")
        if fid:
            drive_state[fid] = {"modifiedTime": mtime, "source": d.metadata.get("source"), "type": d.metadata.get("type")}

    # SALVAGUARDA CRÍTICA: Se a nuvem/Drive falhou e não retornou os documentos,
    # não devemos apagar o Pinecone para não causar amnésia no bot.
    if not docs and meta:
        print(f"[{instance_id}] AVISO: Nenhum documento de conteúdo recebido. Abortando recriação do Pinecone para proteger a memória atual.")
        return PineconeVectorStore(index_name=os.getenv('PINECONE_INDEX_NAME', 'jota-rag'), embedding=embeddings, namespace=str(instance_id)), meta

    if rebuild:
        import traceback as _tb
        print("Rebuild solicitado: recriando índice do zero...")
        chunks = _split_em_chunks(all_docs)
        print(f"Total de chunks gerados: {len(chunks)}")

        if not chunks:
            print("❌ ERRO: nenhum chunk foi gerado — verifique se os documentos têm conteúdo.")
            return None, meta

        vs = None
        import time as _tempo_emb
        for i in range(0, len(chunks), EMBED_BATCH_SIZE):
            lote = chunks[i:i + EMBED_BATCH_SIZE]
            print(f"Gerando embeddings do lote {i} até {i + len(lote)}...")
            for tentativa_emb in range(1, 4):  # até 3 tentativas por lote
                try:
                    if vs is None:
                        import os
                        index_name = os.getenv('PINECONE_INDEX_NAME', 'jota-rag')
                        vs = PineconeVectorStore.from_documents(
                            documents=lote,
                            embedding=embeddings,
                            index_name=index_name,
                            namespace=str(instance_id)
                        )
                    else:
                        vs.add_documents(lote)
                    print(f"  OK Lote {i} indexado com sucesso.")
                    break  # sucesso — próximo lote
                except Exception as e:
                    msg = str(e)
                    if "Connection" in msg or "connection" in msg or "getaddrinfo" in msg or "APIConnection" in type(e).__name__:
                        espera_emb = [10, 30, 60][tentativa_emb - 1]
                        print(f"  Aviso: Conexão falhou no lote {i} (tentativa {tentativa_emb}/3) — aguardando {espera_emb}s...")
                        _tempo_emb.sleep(espera_emb)
                        if tentativa_emb == 3:
                            print(f"  ❌ ERRO no lote {i} após 3 tentativas: {type(e).__name__}: {e}")
                            _tb.print_exc()
                            if vs is not None:
                                print("  Aviso: Salvando índice parcial...")
                                _salvar_vectorstore(vs)
                    else:
                        print(f"  ❌ ERRO no lote {i}: {type(e).__name__}: {e}")
                        _tb.print_exc()
                        # Salva o que foi feito até aqui se possível
                        if vs is not None:
                            print("  Aviso: Salvando índice parcial...")
                            _salvar_vectorstore(vs)
                        break  # erro não-recuperável, para o loop de lotes

        if vs is None:
            print(f"❌ Nenhum embedding gerado. Rebuild falhou para {instance_id}.")
            return None, meta

        _salvar_vectorstore(instance_id, vs)

        novo_meta = {}
        for fid, info in drive_state.items():
            novo_meta[fid] = {
                "modifiedTime": info.get("modifiedTime"),
                "source": info.get("source")
            }
        _salvar_meta(instance_id, novo_meta)
        print(f"Rebuild concluído e meta atualizada para {instance_id}.")
        return vs, novo_meta

    # Incremental
    vs_existente = _carregar_vectorstore(instance_id)
    if vs_existente is None:
        print(f"Índice {instance_id} não encontrado. Fazendo rebuild inicial...")
        return build_brain(instance_id, rebuild=True)

    novos_docs: List[Document] = []
    atualizados: List[str] = []

    for d in docs:
        fid = d.metadata.get("id")
        mtime = d.metadata.get("modifiedTime")
        if not fid:
            continue
        if fid not in meta:
            novos_docs.append(d)
        else:
            if meta[fid].get("modifiedTime") != mtime:
                atualizados.append(fid)

    if atualizados:
        nomes = [drive_state[f].get("source") for f in atualizados if f in drive_state]
        print(f"[{instance_id}] Arquivos atualizados detectados. Fazendo REBUILD automático.")
        print("Atualizados:", nomes)
        return build_brain(instance_id, rebuild=True)

    if not novos_docs:
        print("Nenhum arquivo novo para indexar. Índice já está atualizado.")
        return vs_existente, meta

    print(f"[{instance_id}] Indexação incremental: {len(novos_docs)} documento(s) novo(s).")
    chunks_novos = _split_em_chunks(novos_docs)
    for i in range(0, len(chunks_novos), EMBED_BATCH_SIZE):
        lote = chunks_novos[i:i + EMBED_BATCH_SIZE]
        vs_existente.add_documents(lote)

    _salvar_vectorstore(instance_id, vs_existente)

    for d in novos_docs:
        fid = d.metadata.get("id")
        if fid:
            meta[fid] = {
                "modifiedTime": d.metadata.get("modifiedTime"),
                "source": d.metadata.get("source")
            }
    _salvar_meta(instance_id, meta)
    print(f"[{instance_id}] Indexação incremental concluída e meta atualizada.")
    return vs_existente, meta


# ─────────────────────────────────────────────
# BM25 (Keyword Search)
# ─────────────────────────────────────────────

def _build_bm25_index(instance_id: str, vs):
    """Constrói o índice BM25 com todos os documentos do vectorstore."""
    global _bm25_cache
    if instance_id in _bm25_cache:
        return _bm25_cache[instance_id]

    try:
        from rank_bm25 import BM25Okapi
    except ImportError:
        print("[BM25] rank-bm25 não instalado, pulando keyword search.")
        return None

    # Extrai todos os documentos do FAISS para montar o índice BM25
    try:
        all_docs = list(vs.docstore._dict.values())
        tokenized = [doc.page_content.lower().split() for doc in all_docs]
        _bm25_cache[instance_id] = {"index": BM25Okapi(tokenized), "docs": all_docs}
        print(f"[BM25 | {instance_id}] Índice construído com {len(all_docs)} documentos.")
    except Exception as e:
        print(f"[BM25] Erro ao construir índice: {e}")
        _bm25_cache.pop(instance_id, None)

    return _bm25_cache.get(instance_id)


def _bm25_search(instance_id: str, query: str, vs, k: int = 10) -> List[Document]:
    """Busca por keywords usando BM25."""
    bm25_data = _build_bm25_index(instance_id, vs)
    if not bm25_data:
        return []

    tokenized_query = query.lower().split()
    scores = bm25_data["index"].get_scores(tokenized_query)
    docs = bm25_data["docs"]

    # Ordena por score e retorna os top-k
    ranked_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    return [docs[i] for i in ranked_indices[:k] if scores[i] > 0]


# ─────────────────────────────────────────────
# Reranker (FlashRank)
# ─────────────────────────────────────────────

_reranker_cache = None

def _get_reranker():
    """Carrega o reranker FlashRank uma única vez (modelo local, sem custo de API)."""
    global _reranker_cache
    if _reranker_cache is not None:
        return _reranker_cache
    try:
        import tempfile
        # BUG 6 fix: /tmp/ não existe no Windows — usa diretório temporário do SO
        flashrank_cache = os.path.join(os.path.expanduser("~"), ".cache", "flashrank")
        os.makedirs(flashrank_cache, exist_ok=True)
        from flashrank import Ranker
        _reranker_cache = Ranker(model_name="ms-marco-MiniLM-L-12-v2", cache_dir=flashrank_cache)
        print(f"[Reranker] FlashRank carregado: ms-marco-MiniLM-L-12-v2 (cache: {flashrank_cache})")
    except Exception as e:
        print(f"[Reranker] FlashRank não disponível: {e}. Usando ordem original.")
        _reranker_cache = None
    return _reranker_cache


def _rerank_docs(query: str, docs: List[Document], top_n: int = 5) -> List[Document]:
    """Reordena documentos por relevância usando FlashRank."""
    if not docs:
        return []

    ranker = _get_reranker()
    if ranker is None:
        return docs[:top_n]

    try:
        from flashrank import RerankRequest
        passages = [{"id": i, "text": d.page_content} for i, d in enumerate(docs)]
        request = RerankRequest(query=query, passages=passages)
        results = ranker.rerank(request)
        reranked = [docs[r["id"]] for r in results[:top_n]]
        # BUG encoding fix: usar -> em vez de unicode arrow para compatibilidade Windows cp1252
        print(f"[Reranker] {len(docs)} candidatos -> {len(reranked)} chunks selecionados")
        return reranked
    except Exception as e:
        print(f"[Reranker] Erro durante reranking: {e}. Usando ordem original.")
        return docs[:top_n]





# ─────────────────────────────────────────────
# Query Expansion
# ─────────────────────────────────────────────

def _expand_query(query: str, llm: ChatOpenAI) -> List[str]:
    """
    Usa o LLM para gerar 2 variações da query original.
    Melhora o recall para termos jurídico-condominiais.
    """
    try:
        expansion_prompt = (
            "Você é um assistente de busca especializado em condomínios residenciais. "
            "Dada a pergunta abaixo, gere EXATAMENTE 2 reformulações alternativas, "
            "uma por linha, sem numeração, sem explicação. "
            "Use termos técnicos condominiais e jurídicos brasileiros.\n\n"
            f"Pergunta: {query}\n\nReformulações:"
        )
        response = llm.invoke(expansion_prompt)
        content = response.content if hasattr(response, "content") else str(response)
        variations = [line.strip() for line in content.strip().split("\n") if line.strip()]
        all_queries = [query] + variations[:2]
        print(f"[QueryExpansion] {len(all_queries)} variações geradas para: '{query[:60]}...'")
        return all_queries
    except Exception as e:
        print(f"[QueryExpansion] Erro: {e}. Usando query original.")
        return [query]


# ─────────────────────────────────────────────
# Hybrid Search (FAISS + BM25 combinados)
# ─────────────────────────────────────────────

def _hybrid_search(
    instance_id: str,
    query: str,
    vs,
    llm: ChatOpenAI,
    fetch_k: int = 40,
    bm25_k: int = 30,
) -> List[Document]:
    """
    Realiza busca híbrida:
    1. Query Expansion: gera variações da query
    2. FAISS-MMR: busca semântica com diversidade
    3. BM25: busca por keywords
    4. Union dos candidatos (deduplicado)
    5. FlashRank: reranking final → top 5
    """
    all_queries = _expand_query(query, llm)

    # Coletar candidatos de todas as variações
    candidates: List[Document] = []
    seen_contents = set()

    for q in all_queries:
        # FAISS-MMR (semântica com diversidade)
        try:
            faiss_docs = vs.max_marginal_relevance_search(
                q, k=fetch_k // len(all_queries), fetch_k=fetch_k, lambda_mult=0.6
            )
            for d in faiss_docs:
                key = d.page_content[:200]
                if key not in seen_contents:
                    seen_contents.add(key)
                    candidates.append(d)
        except Exception as e:
            print(f"[HybridSearch] Erro no FAISS para '{q}': {e}")

    # BM25 removido devido à migração para Pinecone.

    print(f"[HybridSearch] {len(candidates)} candidatos únicos antes do reranking")

    # Reranking final com FlashRank, trazendo os 5 mais relevantes
    reranked = _rerank_docs(query, candidates, top_n=5)

    # ── 1. INJEÇÃO DE MEMÓRIA (Aprendizado Manual) ───────────────────────────
    # Dados curtos injetados via /aprender costumam ser descartados pelo FlashRank.
    # Fazemos uma busca direta no Pinecone e os injetamos com prioridade máxima.
    try:
        # Busca direta no vector store
        manual_docs = vs.similarity_search(query, k=3, filter={"type": "conhecimento_local"})
        
        # Filtra apenas os que vieram do banco de dados (manual)
        manual_novos = [
            d for d in manual_docs 
            if (d.metadata.get("source") or "").startswith("db_manual") or d.metadata.get("source") == "whatsapp_aprendizado"
        ]
        
        # Remove duplicatas
        manual_novos = [d for d in manual_novos if d.page_content[:200] not in {r.page_content[:200] for r in reranked}]
        
        if manual_novos:
            for d in manual_novos:
                # Adiciona a tag explícita que o Prompt do LLM reconhece
                d.page_content = f"**CORREÇÃO OU FATO APRENDIDO DIRETAMENTE**: {d.page_content}"
            print(f"[HybridSearch] +{len(manual_novos)} aprendizados manuais injetados no topo da memória")
            reranked = manual_novos + reranked
    except Exception as e:
        print(f"[HybridSearch] Aviso: Falha na injeção de memória manual: {e}")

    # ── 2. INJEÇÃO FINANCEIRA (Anti-amnésia Numérica) ────────────────────────
    # O FlashRank penaliza tabelas numéricas PT-BR.
    # Garantimos que dados financeiros sempre cheguem ao LLM se forem relevantes.
    try:
        fin_docs = vs.similarity_search(query, k=8, filter={"type": "memoria_financeira"})
        fin_novos = [d for d in fin_docs if d.page_content[:200] not in {r.page_content[:200] for r in reranked}]
        if fin_novos:
            print(f"[HybridSearch] +{len(fin_novos)} chunks financeiros adicionados explicitamente")
            reranked = reranked + fin_novos[:3]  # Financeiro no final do contexto para não empurrar memórias manuais
    except Exception as e:
        pass

    return reranked


# ─────────────────────────────────────────────
# JotaChain — Pipeline RAG principal
# ─────────────────────────────────────────────

class JotaChain:
    """
    Pipeline RAG completo do JOTA.

    Fluxo por consulta:
    1. Query Expansion (2 variações via LLM)
    2. Hybrid Search: FAISS-MMR + BM25
    3. Reranking: FlashRank (modelo local)
    4. Prompt enxuto: ~5K tokens fixo + ~2K contexto
    """
    def __init__(self, instance_id: str, vs, llm: ChatOpenAI, llm_chain: LLMChain):
        self.instance_id = instance_id
        self.vs = vs
        self.llm = llm
        self.llm_chain = llm_chain
        self.input_keys = ["query", "chat_history", "user_name"]

    def invoke(self, inputs: dict) -> dict:
        query = inputs.get("query", "")
        chat_history = inputs.get("chat_history", "Sem histórico.")
        user_name = inputs.get("user_name", "Usuário")

        # 1. Hybrid Search: expansão + FAISS + BM25 + reranking → até 6 candidatos
        docs = _hybrid_search(self.instance_id, query, self.vs, self.llm)



        # 3. Monta contexto com fonte
        partes = []
        for i, d in enumerate(docs, 1):
            fonte = d.metadata.get("source", "desconhecido")
            tipo = d.metadata.get("type", "")
            label = f"[Fonte {i}: {fonte}]" if not tipo else f"[Comportamento: {fonte}]"
            partes.append(f"{label}\n{d.page_content}")
        context = "\n\n---\n\n".join(partes)

        # 4. Chama o LLM com prompt enxuto
        response = self.llm_chain.invoke({
            "query": query,
            "chat_history": chat_history,
            "context": context,
            "user_name": user_name
        })

        if isinstance(response, dict):
            answer = response.get("text", str(response))
        elif hasattr(response, "content"):
            answer = response.content
        else:
            answer = str(response)

        return {"result": answer, "source_documents": docs}


# ─────────────────────────────────────────────
# get_qa_chain — Singleton factory
# ─────────────────────────────────────────────

def get_qa_chain(instance_id: str) -> Optional["JotaChain"]:
    """
    Retorna a JotaChain por instância.
    Na primeira chamada, carrega o vectorstore específico.
    """
    global _chain_cache
    if instance_id in _chain_cache:
        return _chain_cache[instance_id]

    vs = _carregar_vectorstore(instance_id)
    if vs is None:
        # Cria um FAISS oco/vazio em memória para não explodir o Chat nem travar a API rodando build_brain sync
        from langchain_community.vectorstores import FAISS
        try:
            from langchain_community.embeddings import HuggingFaceEmbeddings
            embeddings = HuggingFaceEmbeddings(
                model_name="sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
                model_kwargs={"device": "cpu"},
                encode_kwargs={"normalize_embeddings": True},
            )
        except Exception:
            from langchain_openai import OpenAIEmbeddings
            embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_API_KEY, chunk_size=100)
            
        vs = FAISS.from_texts(["O índice desta instância ainda está vazio ou nenhum RAG foi configurado."], embeddings)

    llm = ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        openai_api_key=OPENAI_API_KEY,
        request_timeout=30,
        max_retries=2
    )

    # Template enxuto: ~5K tokens fixos (vs ~60K antes)
    full_template = build_full_template(instance_id)
    PROMPT = PromptTemplate(
        template=full_template,
        input_variables=["context", "query", "chat_history", "user_name"]
    )

    llm_chain = LLMChain(llm=llm, prompt=PROMPT)

    _chain_cache[instance_id] = JotaChain(instance_id=instance_id, vs=vs, llm=llm, llm_chain=llm_chain)
    print(f"[RAG | {instance_id}] JotaChain inicializada com Hybrid Search + Reranker + Query Expansion")
    return _chain_cache[instance_id]


def delete_namespace(instance_id: str):
    try:
        import os
        from pinecone import Pinecone
        pc = Pinecone(api_key=os.getenv('PINECONE_API_KEY'))
        index_name = os.getenv('PINECONE_INDEX_NAME', 'jota-rag')
        index = pc.Index(index_name)
        index.delete(delete_all=True, namespace=str(instance_id))
        print(f'[Pinecone] Namespace {instance_id} deletado com sucesso.')
    except Exception as e:
        print(f'[Pinecone] Erro ao deletar namespace {instance_id}: {e}')
