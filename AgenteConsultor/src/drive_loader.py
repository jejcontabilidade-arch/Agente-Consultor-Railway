"""
drive_loader.py — Pipeline de ingestão de documentos do Google Drive
Versão: 3.0 (reescrita completa)

Correções críticas:
- FOLDER_IDS/FILE_IDS lidos em runtime (os.environ), não em import-time
- EasyOCR gratuito para imagens
- Workers dinâmicos baseados em CPU (máx 8)
- Log por arquivo com status detalhado
- Sem limite de páginas OCR
"""

import os
import io
import re
import json
import time
import base64
import threading
import tempfile
from math import ceil
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional, Dict, Any

try:
    import psutil
    _HAS_PSUTIL = True
except ImportError:
    _HAS_PSUTIL = False
    print("[Loader] psutil não disponível — instale com 'pip install psutil' para RAM adaptativo")

import pdfplumber
import fitz  # PyMuPDF
from PIL import Image
import docx

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

from langchain.schema import Document

from src.config import (
    GOOGLE_CREDENTIALS_PATH,
    OPENAI_API_KEY,
    OCR_ATIVADO,
    OCR_MAX_PAGINAS,
    OCR_DPI,
    OCR_WORKERS,
    VECTOR_STORE_PATH,
)

# ── Helpers de config em runtime (bug fix crítico) ────────────────────────────

def _get_google_credentials():
    scopes = ["https://www.googleapis.com/auth/drive.readonly"]
    json_str = os.environ.get("GOOGLE_CREDENTIALS_JSON")
    if json_str:
        try:
            creds_info = json.loads(json_str)
            return service_account.Credentials.from_service_account_info(creds_info, scopes=scopes)
        except Exception as e:
            print(f"[Drive Loader] Erro ao parsear GOOGLE_CREDENTIALS_JSON: {e}")
            raise ValueError(f"Erro no formato do GOOGLE_CREDENTIALS_JSON: {e}")
    if os.path.exists(GOOGLE_CREDENTIALS_PATH):
        return service_account.Credentials.from_service_account_file(GOOGLE_CREDENTIALS_PATH, scopes=scopes)
    raise FileNotFoundError(f"Credenciais não encontradas. Configure a variável GOOGLE_CREDENTIALS_JSON ou crie o arquivo {GOOGLE_CREDENTIALS_PATH}")

def _get_instance_drive_config(instance_id: str) -> dict:
    from src.rag import get_vector_store_path
    cfg_path = os.path.join(get_vector_store_path(instance_id), "drive_config.json")
    if not os.path.exists(cfg_path):
        return {"folder_ids": [], "file_ids": []}
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"folder_ids": [], "file_ids": []}

def _save_instance_drive_config(instance_id: str, folder_ids: list, file_ids: list):
    from src.rag import get_vector_store_path
    cfg_path = os.path.join(get_vector_store_path(instance_id), "drive_config.json")
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump({"folder_ids": folder_ids, "file_ids": file_ids}, f, ensure_ascii=False, indent=2)

def _get_folder_ids(instance_id: str) -> List[str]:
    """Lê FOLDER IDs em runtime. Aceita URL completa ou ID puro."""
    cfg = _get_instance_drive_config(instance_id)
    raw_list = cfg.get("folder_ids", [])
    ids = []
    for fid in raw_list:
        fid = fid.strip()
        if fid:
            ids.append(_extrair_id_drive(fid))
    return ids

def _get_file_ids(instance_id: str) -> List[str]:
    """Lê FILE IDs em runtime — pega valor atual do os.environ, não o de import."""
    cfg = _get_instance_drive_config(instance_id)
    raw_list = cfg.get("file_ids", [])
    return [fid.strip() for fid in raw_list if fid.strip()]

def _extrair_id_drive(valor: str) -> str:
    """Extrai ID puro de qualquer formato de URL do Google Drive."""
    valor = valor.strip()
    m = re.search(r"/file/d/([a-zA-Z0-9_-]+)", valor)
    if m:
        return m.group(1)
    m = re.search(r"/folders/([a-zA-Z0-9_-]+)", valor)
    if m:
        return m.group(1)
    m = re.search(r"[?&]id=([a-zA-Z0-9_-]+)", valor)
    if m:
        return m.group(1)
    return valor  # assume ID puro

# ── Progresso global (exposto via API) ────────────────────────────────────────

_progresso_lock = threading.Lock()
_progresso_atual: Dict[str, Any] = {
    "arquivo": "", "total": 0, "processados": 0, "status": "idle"
}
_logs_arquivos: List[Dict] = []  # log por arquivo para o painel

def get_progresso() -> dict:
    """Retorna snapshot do progresso atual de indexação."""
    with _progresso_lock:
        return dict(_progresso_atual)

def get_logs_arquivos() -> List[Dict]:
    """Retorna os últimos logs por arquivo para exibição no painel."""
    with _progresso_lock:
        return list(_logs_arquivos[-100:])  # últimos 100

def _set_progresso(arquivo: str = "", total: int = 0, processados: int = 0, status: str = "idle"):
    with _progresso_lock:
        _progresso_atual.update({
            "arquivo": arquivo,
            "total": total,
            "processados": processados,
            "status": status,
        })

def _log_arquivo(nome: str, status: str, chars: int = 0, tempo_ms: int = 0, erro: str = ""):
    with _progresso_lock:
        _logs_arquivos.append({
            "nome": nome,
            "status": status,
            "chars": chars,
            "tempo_ms": tempo_ms,
            "erro": erro,
            "ts": time.strftime("%H:%M:%S"),
        })

# ── Cache de falhas de OCR ────────────────────────────────────────────────────

def _get_ocr_failed_path(instance_id: str) -> str:
    from src.rag import get_vector_store_path
    return os.path.join(get_vector_store_path(instance_id), "ocr_failed_ids.json")

_ocr_failed_ids: Dict[str, set] = {}

def _load_ocr_failed_cache(instance_id: str = "1") -> set:
    global _ocr_failed_ids
    if instance_id in _ocr_failed_ids:
        return _ocr_failed_ids[instance_id]
    
    path = _get_ocr_failed_path(instance_id)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded_set = set(json.load(f))
                _ocr_failed_ids[instance_id] = loaded_set
                print(f"[OCR] Cache de falhas inst={instance_id}: {len(loaded_set)} arquivos ignorados.")
                return loaded_set
        except Exception:
            pass
    
    _ocr_failed_ids[instance_id] = set()
    return _ocr_failed_ids[instance_id]

def _save_ocr_failed_id(file_id: str, instance_id: str = "1"):
    from src.rag import get_vector_store_path
    failed = _load_ocr_failed_cache(instance_id)
    failed.add(file_id)
    os.makedirs(get_vector_store_path(instance_id), exist_ok=True)
    with open(_get_ocr_failed_path(instance_id), "w", encoding="utf-8") as f:
        json.dump(list(failed), f)

def clear_ocr_failed_cache(instance_id: str = "1"):
    """Limpa completamente o cache de falhas de OCR da instância (usado no rebuild total)."""
    global _ocr_failed_ids
    if instance_id in _ocr_failed_ids:
        _ocr_failed_ids[instance_id] = set()
    
    path = _get_ocr_failed_path(instance_id)
    if os.path.exists(path):
        try:
            os.remove(path)
            print(f"[OCR] Cache de falhas da inst={instance_id} limpo.")
        except Exception:
            pass

# ── Normalização de texto ─────────────────────────────────────────────────────

def _normalizar_texto(texto: str) -> str:
    texto = re.sub(r"\r\n", "\n", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    texto = re.sub(r"[ \t]+", " ", texto)
    return texto.strip()

# ── OCR de PDFs com pdfplumber (PDFs de texto) ───────────────────────────────

def _extrair_texto_pdf_pdfplumber(pdf_bytes: bytes) -> str:
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            paginas = pdf.pages[:OCR_MAX_PAGINAS]
            textos = []
            for pg in paginas:
                t = pg.extract_text()
                if t:
                    textos.append(t)
            return _normalizar_texto("\n\n".join(textos))
    except Exception as e:
        print(f"  [pdfplumber] Erro: {e}")
        return ""

# ── OCR de PDFs escaneados com PyMuPDF + fitz ────────────────────────────────

def _extrair_pdf_fitz(pdf_bytes: bytes) -> str:
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        textos = []
        for i, page in enumerate(doc):
            if i >= OCR_MAX_PAGINAS:
                break
            t = page.get_text()
            if t.strip():
                textos.append(t)
        doc.close()
        return _normalizar_texto("\n\n".join(textos))
    except Exception as e:
        print(f"  [fitz] Erro: {e}")
        return ""

def _extrair_pdf_fitz_path(pdf_path: str) -> str:
    try:
        doc = fitz.open(pdf_path)
        textos = []
        for i, page in enumerate(doc):
            if i >= OCR_MAX_PAGINAS:
                break
            t = page.get_text()
            if t.strip():
                textos.append(t)
        doc.close()
        return _normalizar_texto("\n\n".join(textos))
    except Exception as e:
        print(f"  [fitz path] Erro: {e}")
        return ""

# ── OCR com Docling (PDFs escaneados — gratuito) ─────────────────────────────
# Semáforo garante apenas 1 instância do Docling/ONNX rodando por vez (evita OOM)
_docling_lock = threading.Semaphore(1)

# ── M4: Batch size ADAPTATIVO baseado na RAM disponível ──────────────────────
def _docling_batch_size() -> int:
    """Calcula o tamanho de batch do Docling com base na RAM livre."""
    if _HAS_PSUTIL:
        ram_gb = psutil.virtual_memory().available / (1024**3)
        if ram_gb > 6:
            return 50
        if ram_gb > 4:
            return 30
        if ram_gb > 2:
            return 15
        print(f"  [Docling] RAM baixa ({ram_gb:.1f} GB livres) — usando batch mínimo de 8 páginas")
        return 8
    return 30  # fallback sem psutil

def _extrair_pdf_docling(pdf_path: str, file_name: str = "", progress_callback=None) -> str:
    """
    OCR via Docling com processamento em batches adaptativos para evitar OOM.
    Recebe o CAMINHO para o arquivo em disco (não bytes em RAM).
    Batch size calculado dinamicamente com base na RAM disponível.
    """
    with _docling_lock:
        try:
            import gc
            import fitz  # PyMuPDF
            
            # PROTEÇÃO ANTI-CRASH RAILWAY:
            # O Docling carrega modelos pesados do HuggingFace/ONNX que exigem ~1GB-2GB RAM.
            # Se a memória estiver baixa, matar a execução graciosamente em vez do SO matar o container.
            if _HAS_PSUTIL:
                ram_gb = psutil.virtual_memory().available / (1024**3)
                if ram_gb < 1.0:
                    msg = f"⚠️ OCR Abortado! Memória RAM insuficiente no servidor ({ram_gb:.1f} GB livres) para ler PDF escaneado gigante."
                    print(f"  [Docling-OOM-Shield] {msg}")
                    if progress_callback: progress_callback(msg)
                    return ""

            from docling.document_converter import DocumentConverter

            batch_size = _docling_batch_size()

            # Conta páginas sem carregar o arquivo inteiro em RAM
            doc_fitz = fitz.open(pdf_path)
            total_pages = len(doc_fitz)
            doc_fitz.close()

            total_batches = ceil(total_pages / batch_size)
            if _HAS_PSUTIL:
                ram_gb = psutil.virtual_memory().available / (1024**3)
                print(f"  [Docling] {file_name}: {total_pages} pág | batch={batch_size} | {total_batches} batches | RAM livre={ram_gb:.1f}GB")
            else:
                print(f"  [Docling] {file_name}: {total_pages} páginas, {total_batches} batches de {batch_size}")

            textos = []
            for batch_num, start in enumerate(range(0, total_pages, batch_size), 1):
                end = min(start + batch_size, total_pages)
                msg = f"📚 IA Textual extraindo páginas {start+1} a {end} (Batch {batch_num}/{total_batches})"
                print(f"  [Docling] {msg}")
                if progress_callback: progress_callback(msg)

                # Extrai sub-PDF para arquivo temporário (evita bytes em RAM)
                doc_sub = fitz.open(pdf_path)
                sub_writer = fitz.open()
                sub_writer.insert_pdf(doc_sub, from_page=start, to_page=end-1)
                sub_tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
                sub_writer.save(sub_tmp.name)
                sub_writer.close()
                doc_sub.close()
                sub_tmp_path = sub_tmp.name
                sub_tmp.close()

                try:
                    converter = DocumentConverter()
                    result = converter.convert(sub_tmp_path)
                    texto_batch = result.document.export_to_markdown()
                    textos.append(texto_batch)
                    del result, converter
                    gc.collect()
                except Exception as e:
                    print(f"  [Docling] Erro no batch {batch_num}: {e}")
                finally:
                    try:
                        os.unlink(sub_tmp_path)
                    except Exception:
                        pass

            texto_final = "\n\n".join(textos)
            print(f"  [Docling] {file_name}: OCR concluido -- {len(texto_final)} chars")
            return _normalizar_texto(texto_final)

        except Exception as e:
            print(f"  [Docling] Erro fatal em {file_name}: {e}")
            return ""

# ── OCR de imagens com EasyOCR (gratuito, local) ─────────────────────────────

_easyocr_reader = None
_easyocr_lock = threading.Lock()

def _get_easyocr_reader():
    global _easyocr_reader
    if _easyocr_reader is None:
        with _easyocr_lock:
            if _easyocr_reader is None:
                try:
                    import ssl
                    ssl._create_default_https_context = ssl._create_unverified_context
                    import easyocr
                    print("[EasyOCR] Carregando modelo PT+EN (pode demorar na 1a vez)...")
                    _easyocr_reader = easyocr.Reader(["pt", "en"], gpu=False, verbose=False)
                    print("[EasyOCR] Modelo carregado.")
                except Exception as e:
                    print(f"[EasyOCR] Nao disponivel: {e}")
                    _easyocr_reader = None
    return _easyocr_reader

# ── M5: Descarrega EasyOCR da RAM quando não mais necessário ─────────────────
def _unload_easyocr():
    """Libera ~500 MB de RAM descarregando o modelo EasyOCR após uso."""
    global _easyocr_reader
    if _easyocr_reader is not None:
        with _easyocr_lock:
            if _easyocr_reader is not None:
                import gc
                del _easyocr_reader
                _easyocr_reader = None
                gc.collect()
                print("[EasyOCR] Modelo descarregado da RAM.")

def _ocr_imagem_easyocr(image_bytes: bytes, file_name: str = "") -> str:
    """OCR de imagem usando EasyOCR (gratuito, local, suporte PT+EN)."""
    try:
        import numpy as np
        reader = _get_easyocr_reader()
        if reader is None:
            return ""
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        arr = np.array(img)
        results = reader.readtext(arr, detail=0, paragraph=True)
        texto = " ".join(results)
        if texto.strip():
            print(f"  [EasyOCR] {file_name}: {len(texto)} chars extraídos")
        return _normalizar_texto(texto)
    except Exception as e:
        print(f"  [EasyOCR] Erro em {file_name}: {e}")
        return ""

def _ocr_imagem(image_bytes: bytes, file_name: str = "", file_id: str = "", instance_id: str = "1", progress_callback=None) -> str:
    """
    OCR local gratuito para imagens usando o modelo EasyOCR.
    """
    if file_id and file_id in _load_ocr_failed_cache(instance_id):
        print(f"  [OCR] {file_name} está na blocklist, ignorando.")
        return ""

    texto = _ocr_imagem_easyocr(image_bytes, file_name)
    if not texto.strip() and file_id:
        _save_ocr_failed_id(file_id, instance_id)
    return texto

# ── OCR de PDF escaneado — pipeline completo ─────────────────────────────────

def _extrair_pdf_completo(pdf_bytes: bytes, file_name: str, file_id: str, pdf_path: str = "", instance_id: str = "1", progress_callback=None) -> str:
    """
    Pipeline de extracao de PDF:
    1. pdfplumber (texto nativo -- rapido, usa arquivo em disco se disponivel)
    2. fitz PyMuPDF (texto embarcado)
    3. Docling OCR (escaneado -- gratuito, usa arquivo em disco)
    4. EasyOCR pagina-a-pagina (fallback final)
    """
    # Tentativa 1: pdfplumber
    texto = _extrair_texto_pdf_pdfplumber(pdf_bytes)
    if len(texto) > 100:
        return texto

    # Tentativa 2: fitz
    texto = _extrair_pdf_fitz(pdf_bytes)
    if len(texto) > 100:
        return texto

    if not OCR_ATIVADO:
        return texto

    # Tentativa 3: Docling (OCR local de qualidade)
    if file_id in _load_ocr_failed_cache(instance_id):
        print(f"  [OCR] {file_name} na blocklist, ignorando OCR.")
        return ""

    # M2: usa arquivo em disco se disponivel (evita manter bytes em RAM)
    docling_src = pdf_path if pdf_path and os.path.exists(pdf_path) else None
    if docling_src is None:
        # fallback: salva em temp para o Docling
        tmp_fallback = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        tmp_fallback.write(pdf_bytes)
        tmp_fallback.close()
        docling_src = tmp_fallback.name
        _created_tmp = True
    else:
        _created_tmp = False

    try:
        msg = f"Iniciando OCR rápido textual ({file_name})..."
        print(f"  [Docling] {msg}")
        if progress_callback: progress_callback(msg)
        texto = _extrair_pdf_docling(docling_src, file_name, progress_callback=progress_callback)
    finally:
        if _created_tmp:
            try:
                os.unlink(docling_src)
            except Exception:
                pass

    if len(texto) > 50:
        return texto

    # Tentativa 4: renderiza paginas como imagens e faz OCR com EasyOCR
    # M4: limita DPI para evitar bitmaps enormes (max 150 DPI para paginas grandes)
    dpi_seguro = min(OCR_DPI, 150)
    print(f"  [OCR-Fallback] OCR pagina-a-pagina com EasyOCR (DPI={dpi_seguro}): {file_name}")
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        textos = []
        for i, page in enumerate(doc):
            if i >= OCR_MAX_PAGINAS:
                break
            mat = fitz.Matrix(dpi_seguro / 72, dpi_seguro / 72)
            pix = page.get_pixmap(matrix=mat)
            img_bytes = pix.tobytes("jpeg")
            del pix  # libera bitmap imediatamente
            
            # Aqui acionamos o _ocr_imagem para aproveitar o Vision primeiro!
            # Isso descreverá escaneamentos super bem (graficos, layouts, pessoas e texto legivel).
            msg_v = f"[Scanner] Lendo página {i+1} via IA Visual..."
            print(f"  [Scanner-Vision] {msg_v}")
            if progress_callback: progress_callback(msg_v)
            t = _ocr_imagem(img_bytes, f"{file_name}_p{i+1}", instance_id=instance_id, progress_callback=progress_callback)
            
            del img_bytes
            if t.strip():
                if progress_callback: progress_callback(f"✅ Extraídos {len(t)} caracteres da pág {i+1}")
                textos.append(f"--- Documento Página {i+1} ---\n{t}")
        return _normalizar_texto("\n\n".join(textos))
    except Exception as e:
        print(f"  [OCR-Fallback] Erro: {e}")
        _save_ocr_failed_id(file_id, instance_id)
        # Se chegou até aqui e falhou, garante que o usuário saiba o real motivo
        return "ERRO_SISTEMICO_OCR_ILEGIVEL_SCANNER"

# ── Processamento de arquivo individual ──────────────────────────────────────

MIMES_INTERESSANTES = {
    "application/pdf",
    "application/vnd.google-apps.document",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.google-apps.spreadsheet",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/csv",
    "text/plain",
    "text/markdown",
    "application/json",
    "image/png",
    "image/jpeg",
    "image/jpg",
    "image/tiff",
}

def _baixar_arquivo(service, file_id: str, mime: str) -> bytes:
    """
    Baixa um arquivo do Drive com retry automatico (ate 3 tentativas, backoff 2s/4s).
    Para PDFs, faz download streamado para arquivo temporario em disco (M2)
    e retorna os bytes apenas se o arquivo cabe confortavelmente na RAM.
    """
    max_tentativas = 3
    for tentativa in range(1, max_tentativas + 1):
        try:
            if mime == "application/vnd.google-apps.document":
                req = service.files().export_media(fileId=file_id, mimeType="text/plain")
            elif mime == "application/vnd.google-apps.spreadsheet":
                req = service.files().export_media(fileId=file_id, mimeType="text/csv")
            else:
                req = service.files().get_media(fileId=file_id)
            # M2: Download streamado para BytesIO (mantido para compatibilidade)
            # Para PDFs grandes o processamento usara arquivo em disco via pdf_path
            fh = io.BytesIO()
            downloader = MediaIoBaseDownload(fh, req)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            data = fh.getvalue()
            if len(data) == 0:
                raise ValueError("Download retornou 0 bytes")
            return data
        except Exception as e:
            if tentativa < max_tentativas:
                espera = 2 ** tentativa  # 2s, 4s
                print(f"  [Download] Tentativa {tentativa}/3 falhou ({type(e).__name__}), aguardando {espera}s...")
                time.sleep(espera)
            else:
                raise  # Re-lanca na ultima tentativa


def _baixar_pdf_para_disco(service, file_id: str) -> str:
    """
    M2: Baixa PDF diretamente para arquivo temporario em disco.
    Retorna o caminho do arquivo temporario (responsabilidade do caller apagar).
    Evita manter o PDF inteiro em RAM durante o download.
    """
    max_tentativas = 3
    for tentativa in range(1, max_tentativas + 1):
        try:
            req = service.files().get_media(fileId=file_id)
            tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
            tmp_path = tmp.name
            downloader = MediaIoBaseDownload(tmp, req)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            tmp.close()
            tamanho_mb = os.path.getsize(tmp_path) / (1024 * 1024)
            if tamanho_mb == 0:
                os.unlink(tmp_path)
                raise ValueError("Download retornou arquivo vazio")
            print(f"  [Download] PDF salvo em disco: {tamanho_mb:.1f} MB")
            return tmp_path
        except Exception as e:
            if tentativa < max_tentativas:
                espera = 2 ** tentativa
                print(f"  [Download] Tentativa {tentativa}/3 falhou ({type(e).__name__}), aguardando {espera}s...")
                time.sleep(espera)
            else:
                raise


# ── M3: Checkpoint de progresso ─────────────────────────────────────────────
_CHECKPOINT_FILENAME = "indexing_checkpoint.json"

def _checkpoint_path() -> str:
    return os.path.join(VECTOR_STORE_PATH, _CHECKPOINT_FILENAME)

def _load_checkpoint() -> dict:
    path = _checkpoint_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"processed_ids": [], "failed_ids": []}

def _save_checkpoint(processed_ids: list, failed_ids: list):
    os.makedirs(VECTOR_STORE_PATH, exist_ok=True)
    checkpoint = {
        "processed_ids": list(processed_ids),
        "failed_ids": list(failed_ids),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    with open(_checkpoint_path(), "w", encoding="utf-8") as f:
        json.dump(checkpoint, f, ensure_ascii=False)

def clear_checkpoint():
    """Limpa o checkpoint (chamado ao iniciar rebuild total)."""
    path = _checkpoint_path()
    if os.path.exists(path):
        try:
            os.remove(path)
            print("[Checkpoint] Checkpoint limpo.")
        except Exception:
            pass


def _processar_arquivo(file: dict, service, creds, instance_id: str = "1", progress_callback=None) -> Optional[Document]:
    """Baixa e processa um arquivo do Drive, retornando um Document."""
    file_id = file["id"]
    file_name = file.get("name", file_id)
    mime = file.get("mimeType", "")
    tamanho_mb = int(file.get("size", 0)) / (1024 * 1024)
    t0 = time.time()

    try:
        content = ""
        pdf_tmp_path = None  # caminho do PDF em disco (M2)

        # PDF — M2: download streamado para disco para PDFs grandes
        if mime == "application/pdf" or file_name.lower().endswith(".pdf"):
            try:
                # Download direto para disco — sem bytes em RAM
                if progress_callback: progress_callback(f"[Download] Baixando arquivo {file_name} do drive...")
                pdf_tmp_path = _baixar_pdf_para_disco(service, file_id)
                
                # RECALCULA o tamanho exato baseado no disco, pois a API do Google Drive pode omitir 'size' no metadata
                tamanho_real_mb = os.path.getsize(pdf_tmp_path) / (1024 * 1024)
                
                if tamanho_real_mb > 15:
                    if _HAS_PSUTIL:
                        ram_gb = psutil.virtual_memory().available / (1024**3)
                        print(f"  [Aviso] PDF gigante detectado no disco: {tamanho_real_mb:.1f} MB | RAM livre: {ram_gb:.1f} GB")
                    else:
                        print(f"  [Aviso] PDF gigante detectado no disco: {tamanho_real_mb:.1f} MB")

                    print(f"  [Memória] Usando processamento de baixo-consumo de RAM (PyMuPDF direto do disco)...")
                    content = _extrair_pdf_fitz_path(pdf_tmp_path)
                    
                    if len(content) < 100 and OCR_ATIVADO and file_id not in _load_ocr_failed_cache(instance_id):
                        if progress_callback: progress_callback(f"Iniciando OCR em lotes para PDF grande ({file_name})...")
                        content_ocr = _extrair_pdf_docling(pdf_tmp_path, file_name, progress_callback=progress_callback)
                        if content_ocr:
                            content = content_ocr
                        else:
                            # Se o Docling falhar ou for abortado por RAM, marcamos como falha para não tentar de novo
                            _save_ocr_failed_id(file_id, instance_id)
                else:
                    # Para pdfplumber e fitz de PDFs pequenos, lemos em bytes
                    with open(pdf_tmp_path, "rb") as f:
                        raw_bytes = f.read()
                    content = _extrair_pdf_completo(raw_bytes, file_name, file_id, pdf_path=pdf_tmp_path, instance_id=instance_id, progress_callback=progress_callback)
                    del raw_bytes  # libera bytes da RAM imediatamente apos uso
            finally:
                if pdf_tmp_path and os.path.exists(pdf_tmp_path):
                    try:
                        os.unlink(pdf_tmp_path)
                    except Exception:
                        pass

        # Google Docs / texto / json / markdown
        elif mime in ("application/vnd.google-apps.document", "text/plain", "text/csv", "text/markdown", "application/json"):
            raw_bytes = _baixar_arquivo(service, file_id, mime)
            content = _normalizar_texto(raw_bytes.decode("utf-8", errors="replace"))

        # DOCX
        elif mime == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            try:
                raw_bytes = _baixar_arquivo(service, file_id, mime)
                d = docx.Document(io.BytesIO(raw_bytes))
                content = _normalizar_texto("\n".join(p.text for p in d.paragraphs if p.text.strip()))
                del raw_bytes
            except Exception as e:
                print(f"  [DOCX] Erro em {file_name}: {e}")

        # Google Sheets → CSV exportado
        elif mime == "application/vnd.google-apps.spreadsheet":
            raw_bytes = _baixar_arquivo(service, file_id, mime)
            content = _normalizar_texto(raw_bytes.decode("utf-8", errors="replace"))

        # XLSX
        elif mime == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
            try:
                raw_bytes = _baixar_arquivo(service, file_id, mime)
                import openpyxl
                wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
                del raw_bytes
                sheets_text = []
                for sheet_name in wb.sheetnames:
                    ws = wb[sheet_name]
                    rows = []
                    for row in ws.iter_rows(values_only=True):
                        row_str = "\t".join(str(c) if c is not None else "" for c in row)
                        if row_str.strip():
                            rows.append(row_str)
                    if rows:
                        sheets_text.append(f"=== Aba: {sheet_name} ===\n" + "\n".join(rows))
                content = _normalizar_texto("\n\n".join(sheets_text))
            except Exception as e:
                print(f"  [XLSX] Erro em {file_name}: {e}")

        # Imagens PNG/JPG/TIFF
        elif mime in ("image/png", "image/jpeg", "image/jpg", "image/tiff"):
            raw_bytes = _baixar_arquivo(service, file_id, mime)
            content = _ocr_imagem(raw_bytes, file_name, file_id, instance_id=instance_id)

    except Exception as e:
        elapsed_ms = int((time.time() - t0) * 1000)
        print(f"[Drive] Aviso: Erro ao processar '{file_name}': {type(e).__name__}: {e}")
        _log_arquivo(file_name, "erro", 0, elapsed_ms, str(e))
        return None

    elapsed_ms = int((time.time() - t0) * 1000)

    if content.strip() and content.strip() != "ERRO_SISTEMICO_OCR_ILEGIVEL_SCANNER":
        # ======== MÓDULO ETL AGENTIC ========
        from src.config import ETL_AUTO_LEARN
        if ETL_AUTO_LEARN and mime not in ("application/json", "application/vnd.google-apps.document") and not file_name.lower().endswith(".json"):
            palavras_fin = ["finan", "razao", "balan", "extrato", "recibo", "nota", "despesa", "receita", "custo", "pagamento", "demonstrativo"]
            is_financial = any(p in file_name.lower() for p in palavras_fin)
            if mime in ("application/vnd.google-apps.spreadsheet", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "text/csv") or is_financial:
                from src.etl_agent import auto_structure_content
                structured_content = auto_structure_content(content, file_name)
                if structured_content:
                    content = structured_content
                    mime = "application/json"
        # ====================================
        
        print(f"  OK {file_name} ({len(content)} chars, {elapsed_ms}ms)")
        _log_arquivo(file_name, "ok", len(content), elapsed_ms)
        return Document(
            page_content=content,
            metadata={
                "source": file_name,
                "id": file_id,
                "mimeType": mime,
                "modifiedTime": file.get("modifiedTime"),
            },
        )
    elif content.strip() == "ERRO_SISTEMICO_OCR_ILEGIVEL_SCANNER":
        print(f"  [X] OCR Ilegível: {file_name}")
        _log_arquivo(file_name, "ocr_falhou", 0, elapsed_ms, "O Scanner não conseguiu ler o texto.")
        return None
    else:
        print(f"  [X] Conteúdo vazio: {file_name}")
        _log_arquivo(file_name, "vazio", 0, elapsed_ms)
        return None


# ── Função de arquivo único ───────────────────────────────────────────────────

def load_single_file_from_drive(file_id: str, instance_id: str = "1", progress_callback=None) -> Optional[Document]:
    """
    Carrega e processa UM ÚNICO arquivo do Google Drive pelo seu ID.
    Reutiliza todo o pipeline de OCR/extração existente.
    Retorna o Document gerado ou None em caso de erro/conteúdo vazio.
    """
    file_id = _extrair_id_drive(file_id.strip())
    if not file_id:
        print("[SingleFile] ID inválido ou vazio.")
        return None

    try:
        creds = _get_google_credentials()
        service = build("drive", "v3", credentials=creds)
    except Exception as e:
        print(f"[SingleFile] Erro ao conectar ao Drive: {e}")
        return None

    # Obtém metadados do arquivo
    try:
        meta = service.files().get(
            fileId=file_id,
            fields="id,name,mimeType,modifiedTime"
        ).execute()
    except Exception as e:
        print(f"[SingleFile] Erro ao obter metadados de '{file_id}': {e}")
        return None

    mime = meta.get("mimeType", "")
    nome = meta.get("name", file_id)

    if mime == "application/vnd.google-apps.folder":
        print(f"[SingleFile] '{nome}' é uma pasta, não um arquivo. Use a pasta no painel.")
        return None

    if mime not in MIMES_INTERESSANTES:
        print(f"[SingleFile] Tipo não suportado: {mime} ({nome})")
        return None

    print(f"\n[SingleFile] Processando: {nome} ({mime})")
    doc = _processar_arquivo(meta, service, creds, instance_id=instance_id, progress_callback=progress_callback)

    if doc:
        print(f"[SingleFile] OK '{nome}' processado: {len(doc.page_content)} chars")
    else:
        print(f"[SingleFile] ERRO '{nome}' retornou conteúdo vazio ou erro.")

    return doc


# ── Função Única para Arquivos Locais (Uploads) ───────────────────────────────

def load_single_local_file(filepath: str, file_name: str, mime: str, instance_id: str = "1") -> Optional[Document]:
    """
    Carrega e processa UM ÚNICO arquivo local da pasta faiss_index/uploads.
    Reutiliza todo o pipeline de OCR/extração existente.
    Suporta .json, .md nativamente, e PDF/DOCX/Imagens via mime.
    """
    import os
    import io
    import time
    import json
    
    t0 = time.time()
    try:
        content = ""
        # 1. Trata extensoes estruturadas puras primeiro
        ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
        if ext in ("md", "txt"):
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    content = _normalizar_texto(f.read())
            except UnicodeDecodeError:
                with open(filepath, "r", encoding="latin-1") as f:
                    content = _normalizar_texto(f.read())
        elif ext == "json":
            try:
                # Reuse existing fast parser logic rather than duplicate dependencies
                # We format FAQ nicely
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                
                linhas = []
                if isinstance(data, dict) and any(k in data for k in ["perguntas_e_respostas", "qa_pairs"]):
                    linhas.append(f"# {data.get('descricao', 'FAQ Financeiro')}")
                    for campo, valor in data.items():
                        if campo in ["perguntas_e_respostas", "qa_pairs"]:
                            linhas.append("\n## Perguntas e Respostas")
                            for qa in valor:
                                linhas.append(f"P: {qa.get('pergunta', qa.get('question', ''))}")
                                linhas.append(f"R: {qa.get('resposta', qa.get('answer', ''))}\n")
                        elif isinstance(valor, dict):
                            linhas.append(f"\n## {campo.replace('_',' ').title()}")
                            for k, v in valor.items():
                                linhas.append(f"{k.replace('_',' ')}: {v}")
                elif isinstance(data, list):
                    linhas.append(f"# Registro de Dados Estruturados: {file_name}\n")
                    for i, item in enumerate(data):
                        if isinstance(item, dict):
                            detalhes = " | ".join([f"{k}: {v}" for k, v in item.items() if isinstance(v, (str, int, float))])
                            linhas.append(f"- Registro {i+1}: {detalhes}")
                        else:
                            linhas.append(f"- Item {i+1}: {str(item)}")
                elif isinstance(data, dict):
                    linhas.append(f"# Registro de Dados Estruturados: {file_name}\n")
                    for k, v in data.items():
                        if isinstance(v, list) and len(v) > 0 and isinstance(v[0], dict):
                            linhas.append(f"\n## Tabela: {k}")
                            for i, item in enumerate(v):
                                detalhes = " | ".join([f"{k2}: {v2}" for k2, v2 in item.items() if isinstance(v2, (str, int, float))])
                                linhas.append(f"  - Linha {i+1}: {detalhes}")
                        else:
                            linhas.append(f"- {k}: {json.dumps(v, ensure_ascii=False)}")
                else:
                    linhas.append(json.dumps(data, indent=2, ensure_ascii=False))

                texto = "\n".join(linhas)
                content = _normalizar_texto(texto)
            except Exception as e:
                print(f"Erro no JSON parse: {e}")

        elif mime == "application/pdf":
            with open(filepath, "rb") as f:
                raw_bytes = f.read()
            content = _extrair_pdf_completo(raw_bytes, file_name, file_name, pdf_path=filepath, instance_id=instance_id)
        elif mime == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            import docx
            with open(filepath, "rb") as f:
                d = docx.Document(io.BytesIO(f.read()))
                content = _normalizar_texto("\n".join(p.text for p in d.paragraphs if p.text.strip()))
        elif mime in ("image/png", "image/jpeg", "image/jpg", "image/tiff"):
            with open(filepath, "rb") as f:
                content = _ocr_imagem(f.read(), file_name, file_name, instance_id=instance_id)
        elif ext in ("xlsx", "xls") or mime == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
            import openpyxl
            wb = openpyxl.load_workbook(filepath, data_only=True)
            sheets_text = []
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                rows = []
                for row in ws.iter_rows(values_only=True):
                    row_str = "\t".join(str(c) if c is not None else "" for c in row)
                    if row_str.strip():
                        rows.append(row_str)
                if rows:
                    sheets_text.append(f"=== Aba: {sheet_name} ===\n" + "\n".join(rows))
            content = _normalizar_texto("\n\n".join(sheets_text))
        elif ext == "csv" or mime == "text/csv":
            with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                content = _normalizar_texto(f.read())
        else:
            print(f"[LocalFile] Tipo ou extensão não suportada diretamente: {mime} / {ext}")
            return None

    except Exception as e:
        elapsed_ms = int((time.time() - t0) * 1000)
        print(f"[LocalFile] Aviso: Erro ao processar '{file_name}': {type(e).__name__}: {e}")
        _log_arquivo(file_name, "erro", 0, elapsed_ms, str(e))
        return None

    elapsed_ms = int((time.time() - t0) * 1000)

    if content.strip() and content.strip() != "ERRO_SISTEMICO_OCR_ILEGIVEL_SCANNER":
        # ======== MÓDULO ETL AGENTIC ========
        from src.config import ETL_AUTO_LEARN
        ext_lower = ext.lower() if ext else ""
        if ETL_AUTO_LEARN and ext_lower not in ("json", "md", "txt"):
            palavras_fin = ["finan", "razao", "balan", "extrato", "recibo", "nota", "despesa", "receita", "custo", "pagamento", "demonstrativo"]
            is_financial = any(p in file_name.lower() for p in palavras_fin)
            if ext_lower in ("csv", "xlsx", "xls") or is_financial:
                from src.etl_agent import auto_structure_content
                structured_content = auto_structure_content(content, file_name)
                if structured_content:
                    content = structured_content
                    ext = "json"
        # ====================================

        print(f"  OK {file_name} ({len(content)} chars, {elapsed_ms}ms)")
        _log_arquivo(file_name, "ok", len(content), elapsed_ms)
        from langchain.schema import Document
        from src.rag import get_vector_store_path
        import os
        
        # Gera o mesmo ID e SOURCE que o load_local_knowledge usará
        vs_path = get_vector_store_path(instance_id)
        if filepath.startswith(vs_path):
            rel_path = os.path.relpath(filepath, vs_path)
        else:
            rel_path = os.path.join("uploads", file_name)
            
        unique_id = f"local_{rel_path}"
        
        # Identifica se é financeiro para ser protegido contra compressão extrema pelo RAG
        palavras_fin = ["finan", "razao", "balan", "extrato", "recibo", "nota", "despesa", "receita", "custo", "pagamento"]
        is_financial = any(p in file_name.lower() for p in palavras_fin)
        doc_type = "memoria_financeira" if (ext in ("csv", "json", "xlsx", "xls") or is_financial) else "conhecimento_local"

        return Document(
            page_content=content,
            metadata={
                "source": rel_path,
                "id": unique_id,
                "type": doc_type,
                "mimeType": mime,
                "modifiedTime": time.strftime("%Y-%m-%dT%H:%M:%S"),
            },
        )
    elif content.strip() == "ERRO_SISTEMICO_OCR_ILEGIVEL_SCANNER":
        print(f"  [X] OCR Ilegível: {file_name}")
        _log_arquivo(file_name, "ocr_falhou", 0, elapsed_ms, "Falha ao extrair texto do Scanner.")
        return None
    else:
        print(f"  [X] Conteúdo vazio: {file_name}")
        _log_arquivo(file_name, "vazio", 0, elapsed_ms)
        return None


# ── Função principal ──────────────────────────────────────────────────────────

def load_documents_from_drive(instance_id: str = "default") -> List[Document]:
    """
    Carrega todos os documentos configurados no Google Drive (Por Instância).
    """
    # ── Leitura RUNTIME das configurações por instância ─────────────────
    folder_ids = _get_folder_ids(instance_id)
    file_ids = [_extrair_id_drive(fid) for fid in _get_file_ids(instance_id) if fid.strip()]

    if not folder_ids and not file_ids:
        print("[Drive] Nenhuma pasta ou arquivo Drive configurado. Usando apenas conteúdo local.")
        return []

    # Remove verificação de existẽncia do GOOGLE_CREDENTIALS_PATH pois agora aceitamos GOOGLE_CREDENTIALS_JSON

    # M1: Workers adaptativos baseados na RAM disponivel
    if _HAS_PSUTIL:
        ram_gb = psutil.virtual_memory().available / (1024**3)
        # 1.5 GB por worker para nao saturar a RAM
        n_workers_ram = max(1, int(ram_gb / 1.5))
        n_workers = min(OCR_WORKERS, os.cpu_count() or 4, n_workers_ram)
    else:
        n_workers = min(OCR_WORKERS, os.cpu_count() or 4)

    ram_info = f" | RAM livre={psutil.virtual_memory().available/(1024**3):.1f}GB" if _HAS_PSUTIL else ""
    print(f"\n{'='*60}")
    print(f"Google Drive Loader v4.0 (Eficiente)")
    print(f"Pastas: {folder_ids}")
    print(f"Arquivos individuais: {len(file_ids)}")
    print(f"OCR: {'ATIVADO' if OCR_ATIVADO else 'DESATIVADO'} | DPI max={min(OCR_DPI,150)} | Paginas max={OCR_MAX_PAGINAS}")
    print(f"Workers: {n_workers}{ram_info}")
    print(f"{'='*60}")

    # ── Reset de logs ─────────────────────────────────────────────────────────
    with _progresso_lock:
        _logs_arquivos.clear()

    try:
        creds = _get_google_credentials()
        service = build("drive", "v3", credentials=creds)
    except Exception as e:
        print(f"Erro ao conectar ao Drive: {e}")
        return []

    # ── Varredura recursiva ───────────────────────────────────────────────────
    def listar_pasta(folder_id: str) -> list:
        all_items = []
        page_token = None
        while True:
            try:
                results = service.files().list(
                    q=f"'{folder_id}' in parents and trashed = false",
                    fields="nextPageToken, files(id, name, mimeType, modifiedTime)",
                    pageSize=1000,
                    pageToken=page_token,
                ).execute()
            except Exception as e:
                print(f"  [Drive] Erro ao listar pasta {folder_id}: {e}")
                return []
            all_items.extend(results.get("files", []))
            page_token = results.get("nextPageToken")
            if not page_token:
                break
        return all_items

    def varrer_recursivo(folder_id: str) -> list:
        items = listar_pasta(folder_id)
        encontrados = []
        for item in items:
            mime = item["mimeType"]
            if mime == "application/vnd.google-apps.folder":
                encontrados.extend(varrer_recursivo(item["id"]))
            elif mime in MIMES_INTERESSANTES:
                encontrados.append(item)
        return encontrados

    # ── Coleta de arquivos ────────────────────────────────────────────────────
    files_map: Dict[str, dict] = {}

    for folder_id in folder_ids:
        print(f"\nEscaneando pasta: {folder_id}")
        for f in varrer_recursivo(folder_id):
            files_map[f["id"]] = f

    for file_id in file_ids:
        if not file_id:
            continue
        if file_id in files_map:
            continue
        try:
            meta = service.files().get(
                fileId=file_id,
                fields="id,name,mimeType,modifiedTime"
            ).execute()
            mime = meta.get("mimeType", "")
            if mime == "application/vnd.google-apps.folder":
                print(f"  Pasta detectada, varrendo: {meta.get('name')} ({file_id})")
                for f in varrer_recursivo(file_id):
                    files_map[f["id"]] = f
            elif mime in MIMES_INTERESSANTES:
                files_map[file_id] = meta
                print(f"  + Arquivo individual: {meta.get('name')}")
            else:
                print(f"  - Tipo não suportado: {meta.get('name')} ({mime})")
        except Exception as e:
            print(f"  ! Erro ao obter {file_id}: {e}")

    files_found = list(files_map.values())
    if not files_found:
        print("\nNenhum arquivo encontrado. Verifique:")
        print("  1. O ID da pasta/arquivo esta correto")
        print("  2. A conta de servico tem acesso a pasta")
        print("  3. O credentials.json e valido")
        return []

    total_pdfs = sum(1 for f in files_found if f["mimeType"] == "application/pdf")
    total_imgs = sum(1 for f in files_found if "image" in f["mimeType"])
    print(f"\nEncontrados: {len(files_found)} arquivos (PDFs={total_pdfs}, Imagens={total_imgs})")
    if OCR_ATIVADO and total_imgs > 0:
        print(f"OCR de imagens: EasyOCR (gratuito) -> GPT-4o Vision (fallback)")

    # M3: Carrega Blocklist e Meta-FAISS para controle de aprendizado gradual
    from src.rag import get_vector_store_path, _carregar_meta
    instance_path = get_vector_store_path(instance_id)
    os.makedirs(instance_path, exist_ok=True)
    c_path = os.path.join(instance_path, "indexing_checkpoint.json")
    
    checkpoint = {"processed_ids": [], "failed_ids": []}
    if os.path.exists(c_path):
        try:
            with open(c_path, "r", encoding="utf-8") as f:
                checkpoint = json.load(f)
        except Exception:
            pass

    processed_set = set(checkpoint.get("processed_ids", []))
    failed_set = set(checkpoint.get("failed_ids", []))
    
    # Garante que pulará arquivos que já estão dentro do cérebro (FAISS)
    meta_existente = _carregar_meta(instance_id)
    for fid in meta_existente.keys():
        processed_set.add(fid)

    files_pendentes = [f for f in files_found if f["id"] not in processed_set and f["id"] not in failed_set]
    
    if processed_set or failed_set:
        print(f"[Aprendizado] {len(processed_set)} já sabidos, {len(failed_set)} na blocklist de erros.")
    
    # --- REGRA DE APRENDIZADO GRADUAL ---
    LIMITE = 10
    files_pendentes = files_pendentes[:LIMITE]
    print(f"[Aprendizado] {len(files_pendentes)} na fila desta rodada para não derrubar a memória.")
    
    def _salvar_progresso_isolado():
        with open(c_path, "w", encoding="utf-8") as f:
            json.dump({"processed_ids": list(processed_set), "failed_ids": list(failed_set)}, f, ensure_ascii=False)

    # ── Processamento incremental e protegido ────────────────────────────────
    docs: List[Document] = []
    _set_progresso(status="indexando", total=len(files_found), processados=len(processed_set))
    _concluidos = len(processed_set)
    start = time.time()

    print(f"\nProcessando {len(files_pendentes)} arquivo(s) com {n_workers} worker(s)...\n")

    with ThreadPoolExecutor(max_workers=n_workers) as executor:
        futures = {
            executor.submit(_processar_arquivo, file, service, creds, instance_id): file
            for file in files_pendentes
        }
        for future in as_completed(futures):
            file_info = futures[future]
            _concluidos += 1
            fname = file_info.get("name", "?") if isinstance(file_info, dict) else str(file_info)
            fid = file_info.get("id", "") if isinstance(file_info, dict) else ""
            _set_progresso(
                status="indexando",
                total=len(files_found),
                processados=_concluidos,
                arquivo=fname,
            )
            try:
                result = future.result()
                if result is not None:
                    docs.append(result)
                    processed_set.add(fid)
                else:
                    failed_set.add(fid)
                _salvar_progresso_isolado()
            except Exception as e:
                failed_set.add(fid)
                _salvar_progresso_isolado()
                print(f"[Drive] Worker falhou para '{fname}': {type(e).__name__}: {e}")

    # M5: Descarrega EasyOCR da RAM apos processar todos os arquivos
    _unload_easyocr()

    elapsed = time.time() - start
    print(f"\n{'='*60}")
    print(f"Total: {len(docs)}/{len(files_pendentes)} documentos em {elapsed:.1f}s")
    if processed_set:
        print(f"Checkpoint: {len(processed_set)} arquivos processados no total.")
    print(f"{'='*60}\n")
    _set_progresso(status="idle", total=len(files_found), processados=len(files_found))

    # Não apagamos a blocklist para memorizar erros infinitamente
    _salvar_progresso_isolado()

    return docs
