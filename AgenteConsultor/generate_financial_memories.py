"""
generate_financial_memories.py
================================
Gera arquivos .md estruturados com dados financeiros mensais dos balancetes do Drive.

Como funciona:
1. Lista os PDFs de balancetes/relatórios no Google Drive
2. Faz download de cada PDF
3. Usa GPT-4o para extrair dados financeiros estruturados (tabelas, saldos, rubricas)
4. Gera um arquivo .md por mês em faiss_index/
5. Esses .md são carregados automaticamente pelo load_local_knowledge() no próximo rebuild

Por que isso funciona melhor que OCR+chunking:
- Tabelas de PDF são fragmentadas pelo RecursiveTextSplitter
- GPT-4o lê tabelas corretamente e gera texto estruturado e denso
- O .md fica como um chunk coeso com todos os dados do mês indexados juntos

Uso:
    # Gera memórias para todos os balancetes não processados (incremental)
    python generate_financial_memories.py

    # Força regerar todos (mesmo que já existam)
    python generate_financial_memories.py --force

    # Testa com um PDF específico
    python generate_financial_memories.py --file "ID_DO_ARQUIVO_NO_DRIVE"
"""

import os
import sys
import json
import re
import io
import argparse
import base64
from datetime import datetime
from pathlib import Path
from typing import Optional

# ── Carrega .env ─────────────────────────────────────────────────────────────
from dotenv import load_dotenv
load_dotenv()

OPENAI_API_KEY        = os.environ.get("OPENAI_API_KEY", "")
CREDENTIALS_PATH      = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
DRIVE_FOLDER_IDS_RAW  = os.environ.get("GOOGLE_DRIVE_FOLDER_IDS", "")
DRIVE_FILE_IDS_RAW    = os.environ.get("GOOGLE_DRIVE_FILE_IDS", "")
VECTOR_STORE_PATH     = os.environ.get("VECTOR_STORE_PATH", "faiss_index")
MEMORIES_DIR          = os.path.join(VECTOR_STORE_PATH, "financial_memories")
MEMORIES_META_FILE    = os.path.join(MEMORIES_DIR, "_financial_meta.json")

# Palavras-chave para identificar PDFs financeiros (case-insensitive)
FINANCIAL_KEYWORDS = [
    "balancete", "demonstrativo", "razao", "razão",
    "receita", "despesa", "financeiro", "contabil", "contábil",
    "abril", "maio", "junho", "julho", "agosto", "setembro",
    "outubro", "novembro", "dezembro", "janeiro", "fevereiro", "marco",
    "2024", "2025", "2026",
    "real paris",
]

EXTRACTION_PROMPT = """Você é um especialista em contabilidade condominial. Analise este PDF de balancete/relatório financeiro do Condomínio Real Paris e extraia TODAS as informações em formato markdown estruturado.

REGRAS:
1. Extraia TODOS os valores numéricos com suas descrições exatas
2. Preserve nomes de empresas, rubricas e categorias exatamente como aparecem
3. Mantenha datas e períodos de referência
4. Use tabelas markdown para dados tabulares
5. Indique claramente o mês/ano de referência no início

ESTRUTURA DO OUTPUT:
# Balancete Financeiro — [MÊS/ANO]

## Identificação
- Período: [datas]  
- Condomínio: Condomínio Real Paris
- Responsável contábil: [nome se disponível]

## Saldos Gerais
| Indicador | Valor (R$) |
|-----------|------------|
| Saldo Anterior / Saldo Inicial | [valor] |
| Total de Receitas | [valor] |
| Total de Despesas | [valor] |
| Resultado do Mês | [valor] |
| Saldo Final / Saldo Atual | [valor] |

## Receitas Detalhadas
[todas as rubricas com valores]

## Despesas Detalhadas
[todas as rubricas com valores — inclua CADA item separado]

## Disponibilidades Bancárias
[contas bancárias com saldos]

## Observações
[qualquer dado relevante adicional]

Extraia TUDO que encontrar, sem omitir nenhum valor. Se uma tabela estiver ilegível, descreva o que conseguiu ler."""


def _build_drive_service():
    """Cria cliente da API do Google Drive."""
    if not CREDENTIALS_PATH or not os.path.exists(CREDENTIALS_PATH):
        print(f"[Drive] Credenciais não encontradas: {CREDENTIALS_PATH}")
        return None
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        creds = service_account.Credentials.from_service_account_file(
            CREDENTIALS_PATH,
            scopes=["https://www.googleapis.com/auth/drive.readonly"]
        )
        return build("drive", "v3", credentials=creds)
    except Exception as e:
        print(f"[Drive] Erro ao criar cliente: {e}")
        return None


def _list_pdfs_in_folders(service, folder_ids: list[str]) -> list[dict]:
    """Lista todos os PDFs nas pastas configuradas do Drive."""
    all_files = []
    seen_ids = set()
    
    for folder_id in folder_ids:
        folder_id = folder_id.strip()
        if not folder_id:
            continue
        try:
            query = f"'{folder_id}' in parents and mimeType='application/pdf' and trashed=false"
            page_token = None
            while True:
                response = service.files().list(
                    q=query,
                    fields="nextPageToken, files(id, name, modifiedTime, size)",
                    pageToken=page_token,
                    pageSize=100
                ).execute()
                
                for f in response.get("files", []):
                    if f["id"] not in seen_ids:
                        seen_ids.add(f["id"])
                        all_files.append(f)
                
                page_token = response.get("nextPageToken")
                if not page_token:
                    break
        except Exception as e:
            print(f"[Drive] Erro ao listar pasta {folder_id}: {e}")
    
    return all_files


def _is_financial_pdf(filename: str) -> bool:
    """Verifica se um PDF parece ser um documento financeiro."""
    name_lower = filename.lower()
    return any(kw in name_lower for kw in FINANCIAL_KEYWORDS)


def _download_pdf(service, file_id: str) -> Optional[bytes]:
    """Baixa um PDF do Drive e retorna os bytes."""
    try:
        from googleapiclient.http import MediaIoBaseDownload
        request = service.files().get_media(fileId=file_id)
        buffer = io.BytesIO()
        downloader = MediaIoBaseDownload(buffer, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        return buffer.getvalue()
    except Exception as e:
        print(f"[Drive] Erro ao baixar {file_id}: {e}")
        return None


def _extract_financial_data_from_pdf(pdf_bytes: bytes, filename: str) -> str:
    """
    Usa GPT-4o para extrair dados financeiros estruturados de um PDF.
    Converte as primeiras N páginas em imagens e envia para GPT-4o Vision.
    """
    import openai
    
    client = openai.OpenAI(api_key=OPENAI_API_KEY)
    
    # Converte PDF em imagens (até 15 páginas — balancetes geralmente são curtos)
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        max_pages = min(len(doc), 20)
        print(f"  [Vision] PDF com {len(doc)} páginas — processando {max_pages} páginas")
        
        images_b64 = []
        for i in range(max_pages):
            page = doc[i]
            # Renderiza em resolução adequada (sem exagerar para não gastar tokens)
            pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
            img_bytes = pix.tobytes("png")
            img_b64 = base64.b64encode(img_bytes).decode("utf-8")
            images_b64.append(img_b64)
        doc.close()
        
    except Exception as e:
        print(f"  [Vision] Erro ao converter PDF em imagens: {e}")
        # Fallback: tenta extrair texto direto via pdfplumber
        return _extract_via_pdfplumber(pdf_bytes, filename)
    
    # Monta mensagem para GPT-4o com todas as imagens
    content = [{"type": "text", "text": f"Arquivo: {filename}\n\n{EXTRACTION_PROMPT}"}]
    for img_b64 in images_b64:
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/png;base64,{img_b64}", "detail": "high"}
        })
    
    print(f"  [Vision] Enviando {len(images_b64)} páginas para GPT-4o...")
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": content}],
            max_tokens=4000,
            temperature=0
        )
        extracted = response.choices[0].message.content
        print(f"  [Vision] Extração concluída — {len(extracted)} caracteres gerados")
        return extracted
    except Exception as e:
        print(f"  [Vision] Erro GPT-4o: {e}")
        return _extract_via_pdfplumber(pdf_bytes, filename)


def _extract_via_pdfplumber(pdf_bytes: bytes, filename: str) -> str:
    """Fallback: extrai texto via pdfplumber (sem Vision)."""
    try:
        import pdfplumber
        text_parts = [f"# Documento Financeiro — {filename}\n\n"]
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for i, page in enumerate(pdf.pages[:20]):
                text = page.extract_text() or ""
                if text.strip():
                    text_parts.append(f"## Página {i+1}\n{text}\n")
                # Tenta extrair tabelas
                for table in (page.extract_tables() or []):
                    rows = []
                    for row in table:
                        if row:
                            rows.append(" | ".join(str(c or "").strip() for c in row))
                    if rows:
                        text_parts.append("\n" + "\n".join(rows) + "\n")
        result = "\n".join(text_parts)
        print(f"  [pdfplumber] Extraídos {len(result)} caracteres via fallback")
        return result
    except Exception as e:
        print(f"  [pdfplumber] Erro: {e}")
        return f"# {filename}\n\nErro na extração: {e}"


def _load_meta() -> dict:
    """Carrega metadados dos arquivos já processados."""
    if os.path.exists(MEMORIES_META_FILE):
        with open(MEMORIES_META_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_meta(meta: dict) -> None:
    """Salva metadados."""
    os.makedirs(MEMORIES_DIR, exist_ok=True)
    with open(MEMORIES_META_FILE, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)


def _safe_filename(name: str) -> str:
    """Sanitiza nome de arquivo."""
    name = re.sub(r'[<>:"/\\|?*]', '_', name)
    name = re.sub(r'\.pdf$', '', name, flags=re.IGNORECASE)
    return name + ".md"


def generate_memories(force: bool = False, file_id_filter: Optional[str] = None):
    """
    Pipeline principal de geração de memórias financeiras.
    
    Args:
        force: Se True, regera mesmo arquivos já processados
        file_id_filter: Se fornecido, processa apenas esse arquivo específico
    """
    print("\n" + "="*60)
    print("  JOTA — Gerador de Memórias Financeiras")
    print("="*60)
    print(f"  Destino: {MEMORIES_DIR}")
    print(f"  Forçar regeneação: {force}")
    print()
    
    os.makedirs(MEMORIES_DIR, exist_ok=True)
    meta = _load_meta()
    
    # Constrói cliente do Drive
    service = _build_drive_service()
    if service is None:
        print("[ERRO] Não foi possível conectar ao Google Drive.")
        sys.exit(1)
    
    # Lista arquivos a processar
    folder_ids = [fid.strip() for fid in DRIVE_FOLDER_IDS_RAW.split(",") if fid.strip()]
    file_ids_extra = [fid.strip() for fid in DRIVE_FILE_IDS_RAW.split(",") if fid.strip()]
    
    all_pdfs = []
    
    if file_id_filter:
        # Modo de teste com arquivo específico
        try:
            file_info = service.files().get(fileId=file_id_filter, fields="id,name,modifiedTime").execute()
            all_pdfs = [file_info]
        except Exception as e:
            print(f"[ERRO] Não foi possível obter o arquivo {file_id_filter}: {e}")
            sys.exit(1)
    else:
        # Lista PDFs das pastas
        if folder_ids:
            pdfs_from_folders = _list_pdfs_in_folders(service, folder_ids)
            all_pdfs.extend(pdfs_from_folders)
            print(f"[Drive] {len(pdfs_from_folders)} PDFs encontrados nas pastas configuradas")
        
        # Adiciona arquivos extras pelo ID
        for fid in file_ids_extra:
            try:
                file_info = service.files().get(fileId=fid, fields="id,name,modifiedTime").execute()
                if file_info["id"] not in {f["id"] for f in all_pdfs}:
                    all_pdfs.append(file_info)
            except Exception as e:
                print(f"[Drive] Erro ao obter arquivo {fid}: {e}")
    
    # Filtra apenas PDFs financeiros
    financial_pdfs = [f for f in all_pdfs if _is_financial_pdf(f.get("name", ""))]
    non_financial = len(all_pdfs) - len(financial_pdfs)
    
    print(f"[Filtro] {len(financial_pdfs)} PDFs financeiros identificados ({non_financial} ignorados)")
    
    if not financial_pdfs:
        print("\n[AVISO] Nenhum PDF financeiro encontrado.")
        print("  Verifique se os nomes dos arquivos contêm palavras como:")
        print("  'balancete', 'demonstrativo', 'abril', 'maio', etc.")
        print("\n  Todos os PDFs encontrados:")
        for f in all_pdfs[:20]:
            print(f"    - {f.get('name', '?')}")
        return
    
    # Processa cada PDF
    generated = 0
    skipped = 0
    errors = 0
    
    for pdf_info in financial_pdfs:
        fid = pdf_info["id"]
        fname = pdf_info.get("name", fid)
        mtime = pdf_info.get("modifiedTime", "")
        
        output_path = os.path.join(MEMORIES_DIR, _safe_filename(fname))
        
        # Verifica se já foi processado e não mudou
        if not force and fid in meta:
            cached = meta[fid]
            if cached.get("modifiedTime") == mtime and os.path.exists(output_path):
                print(f"  SKIP  {fname} (já processado, sem mudanças)")
                skipped += 1
                continue
        
        print(f"\n  PROC  {fname}")
        print(f"        Baixando PDF do Drive...")
        
        pdf_bytes = _download_pdf(service, fid)
        if not pdf_bytes:
            print(f"        [ERRO] Falha no download")
            errors += 1
            continue
        
        print(f"        {len(pdf_bytes):,} bytes baixados — extraindo dados com GPT-4o...")
        
        # Extrai dados financeiros
        extracted = _extract_financial_data_from_pdf(pdf_bytes, fname)
        
        if not extracted or len(extracted) < 100:
            print(f"        [AVISO] Extração retornou conteúdo muito curto — pulando")
            errors += 1
            continue
        
        # Adiciona metadados ao topo do .md
        header = f"""<!-- JOTA FINANCIAL MEMORY -->
<!-- Fonte: {fname} -->
<!-- ID Drive: {fid} -->
<!-- Gerado em: {datetime.now().strftime('%Y-%m-%d %H:%M')} -->
<!-- Modificado no Drive: {mtime} -->

"""
        full_content = header + extracted
        
        # Salva o .md
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(full_content)
        
        # Atualiza metadados
        meta[fid] = {
            "name": fname,
            "modifiedTime": mtime,
            "output": output_path,
            "generated_at": datetime.now().isoformat(),
            "chars": len(extracted)
        }
        _save_meta(meta)
        
        print(f"        SALVO → {output_path} ({len(extracted):,} chars)")
        generated += 1
    
    print("\n" + "="*60)
    print(f"  Gerados: {generated}  |  Pulados: {skipped}  |  Erros: {errors}")
    print("="*60)
    
    if generated > 0:
        print(f"\n✅ {generated} memórias financeiras salvas em {MEMORIES_DIR}/")
        print("\n⚡ Para atualizar o índice do JOTA com as novas memórias, execute:")
        print("   python -c \"from src.rag import build_brain; build_brain(rebuild=True)\"")
        print("\n   Ou use o botão '🔄 Re-indexar TUDO' no painel admin.")
    else:
        print("\nNenhum arquivo novo gerado.")


def main():
    parser = argparse.ArgumentParser(
        description="Gera memórias financeiras .md a partir dos PDFs do Google Drive"
    )
    parser.add_argument("--force", action="store_true",
                        help="Regera todos os arquivos, mesmo os já processados")
    parser.add_argument("--file", type=str, default=None,
                        help="Processa apenas este ID de arquivo do Drive (para teste)")
    args = parser.parse_args()
    
    generate_memories(force=args.force, file_id_filter=args.file)


if __name__ == "__main__":
    main()
