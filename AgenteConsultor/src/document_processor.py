import io
import os
import pdfplumber
import fitz  # PyMuPDF
from PIL import Image
import docx

from google.cloud import vision
from src.utils.config_manager import config_manager
import re


def _normalizar_texto(texto: str) -> str:
    """Normaliza espaços e remove excesso de quebras."""
    texto = texto or ""
    texto = texto.replace("\\x00", "")
    texto = re.sub(r"\\n{3,}", "\\n\\n", texto)
    texto = re.sub(r"[ \\t]{2,}", " ", texto)
    return texto.strip()


def _extrair_texto_pdf_pdfplumber(pdf_bytes: bytes) -> str:
    """Extrai texto de um PDF 'textual' usando pdfplumber."""
    partes = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            t = page.extract_text()
            if t:
                t = t.strip()
                if t:
                    partes.append(t)
    return _normalizar_texto("\\n\\n".join(partes))


def _ocr_pdf_google_vision(pdf_bytes: bytes, max_paginas: int, dpi: int) -> str:
    """
    Faz OCR página-a-página (PDF -> imagem) usando Google Vision.
    """
    try:
        client = vision.ImageAnnotatorClient()
    except Exception as e:
        print(f"Erro ao inicializar cliente Vision API: {e}")
        return ""

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total_paginas = min(len(doc), max_paginas)

    textos = []
    for i in range(total_paginas):
        try:
            page = doc.load_page(i)
            mat = fitz.Matrix(dpi / 72, dpi / 72)
            pix = page.get_pixmap(matrix=mat, alpha=False)

            # Substitui conversão via PIL PIL.Image pela função nativa do PyMuPDF
            # Isso evita erros quando as páginas têm espaços de cores diferentes de RGB
            content = pix.tobytes("png")

            image = vision.Image(content=content)
            response = client.document_text_detection(image=image)

            if response.error.message:
                print(f"Aviso no OCR da página {i+1} do PDF: {response.error.message}")
                continue

            page_text = (response.full_text_annotation.text or "").strip()
            if page_text:
                textos.append(page_text)

        except Exception as page_err:
            print(f"Erro inesperado no OCR da página {i+1}: {page_err}")
            continue

    return _normalizar_texto("\\n\\n".join(textos))


def _ocr_imagem_google_vision(image_bytes: bytes) -> str:
    """
    Faz OCR direto de uma imagem (PNG, JPEG, etc.) usando Google Vision.
    """
    try:
        client = vision.ImageAnnotatorClient()
        image = vision. Image(content=image_bytes)
        response = client.document_text_detection(image=image)

        if response.error.message:
            print(f"Erro no Google Vision (Imagem): {response.error.message}")
            return ""

        texto = (response.full_text_annotation.text or "").strip()
        return _normalizar_texto(texto)
    except Exception as e:
        print(f"Erro ao processar imagem no Vision: {e}")
        return ""


def extrair_texto_de_documento(file_bytes: bytes, mime_type: str, filename: str) -> str:
    """
    Extrai texto de um documento enviado via WhatsApp.
    
    Args:
        file_bytes: Conteúdo binário do arquivo
        mime_type: MIME tipo do arquivo
        filename: Nome do arquivo
        
    Returns:
        Texto extraído do documento
    """
    content = ""
    
    try:
        ocr_ativado = config_manager.get("OCR_ATIVADO", "1") == "1"
        ocr_max_paginas = int(config_manager.get("OCR_MAX_PAGINAS", "999"))
        ocr_dpi = int(config_manager.get("OCR_DPI", "200"))

        # === PDFs ===
        if mime_type == "application/pdf":
            try:
                content = _extrair_texto_pdf_pdfplumber(file_bytes)
            except Exception as pdf_err:
                print(f"Erro na extração textual via pdfplumber de {filename}: {pdf_err}")
                content = ""
            
            if (not content.strip()) and ocr_ativado:
                print(f"PDF sem texto detectado ou com erro (provável scan). Rodando OCR: {filename}")
                try:
                    content = _ocr_pdf_google_vision(
                        pdf_bytes=file_bytes,
                        max_paginas=ocr_max_paginas,
                        dpi=ocr_dpi
                    )
                except Exception as ocr_err:
                    print(f"OCR falhou para {filename}: {ocr_err}")
                    content = ""
        
        # === DOCX ===
        elif mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            docx_io = io.BytesIO(file_bytes)
            doc_obj = docx.Document(docx_io)
            content = "\\n".join([para.text for para in doc_obj.paragraphs])
            content = _normalizar_texto(content)
        
        # === Text formats ===
        elif mime_type == "text/plain":
            content = file_bytes.decode("utf-8", errors="ignore")
            content = _normalizar_texto(content)
        
        elif mime_type == "text/markdown" or filename.lower().endswith('.md'):
            content = file_bytes.decode("utf-8", errors="ignore")
            content = _normalizar_texto(content)
        
        # === HTML ===
        elif mime_type in ["text/html", "application/xhtml+xml"] or filename.lower().endswith(('.html', '.htm')):
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(file_bytes, 'html.parser')
            # Remove scripts and styles
            for script in soup(["script", "style"]):
                script.decompose()
            content = soup.get_text()
            content = _normalizar_texto(content)
        
        # === JSON ===
        elif mime_type == "application/json" or filename.lower().endswith('.json'):
            import json
            data = json.loads(file_bytes.decode("utf-8", errors="ignore"))
            content = json.dumps(data, indent=2, ensure_ascii=False)
        
        # === XML ===
        elif mime_type in ["application/xml", "text/xml"] or filename.lower().endswith('.xml'):
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(file_bytes, 'xml')
            content = soup.get_text()
            content = _normalizar_texto(content)
        
        # === YAML ===
        elif mime_type == "text/yaml" or filename.lower().endswith(('.yaml', '.yml')):
            import yaml
            data = yaml.safe_load(file_bytes.decode("utf-8", errors="ignore"))
            import json
            content = json.dumps(data, indent=2, ensure_ascii=False)
        
        # === XLSX (Excel) ===
        elif mime_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" or filename.lower().endswith('.xlsx'):
            import pandas as pd
            excel_io = io.BytesIO(file_bytes)
            # Read all sheets
            xls = pd.ExcelFile(excel_io)
            sheets_text = []
            for sheet_name in xls.sheet_names:
                df = pd.read_excel(excel_io, sheet_name=sheet_name)
                sheets_text.append(f"=== {sheet_name} ===\\n{df.to_string()}")
            content = "\\n\\n".join(sheets_text)
            content = _normalizar_texto(content)
        
        # === CSV ===
        elif mime_type == "text/csv" or filename.lower().endswith('.csv'):
            import pandas as pd
            csv_io = io.BytesIO(file_bytes)
            df = pd.read_csv(csv_io)
            content = df.to_string()
            content = _normalizar_texto(content)
        
        # === ODS (LibreOffice) ===
        elif mime_type == "application/vnd.oasis.opendocument.spreadsheet" or filename.lower().endswith('.ods'):
            import pandas as pd
            ods_io = io.BytesIO(file_bytes)
            # pandas can read ODS with odfpy
            try:
                df = pd.read_excel(ods_io, engine='odf')
                content = df.to_string()
                content = _normalizar_texto(content)
            except Exception as e:
                print(f"Erro ao ler ODS {filename}: {e}")
        
        # === PPTX (PowerPoint) ===
        elif mime_type == "application/vnd.openxmlformats-officedocument.presentationml.presentation" or filename.lower().endswith('.pptx'):
            from pptx import Presentation
            pptx_io = io.BytesIO(file_bytes)
            prs = Presentation(pptx_io)
            slides_text = []
            for i, slide in enumerate(prs.slides, 1):
                slide_text = f"=== Slide {i} ==="
                for shape in slide.shapes:
                    if hasattr(shape, "text"):
                        slide_text += "\\n" + shape.text
                slides_text.append(slide_text)
            content = "\\n\\n".join(slides_text)
            content = _normalizar_texto(content)
        
        # === EML (Email) ===
        elif mime_type == "message/rfc822" or filename.lower().endswith('.eml'):
            import email
            msg = email.message_from_bytes(file_bytes)
            parts = []
            parts.append(f"De: {msg.get('From', 'N/A')}")
            parts.append(f"Para: {msg.get('To', 'N/A')}")
            parts.append(f"Assunto: {msg.get('Subject', 'N/A')}")
            parts.append(f"Data: {msg.get('Date', 'N/A')}")
            parts.append("\\n--- Corpo do Email ---\\n")
            
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        parts.append(part.get_payload(decode=True).decode(errors='ignore'))
            else:
                parts.append(msg.get_payload(decode=True).decode(errors='ignore'))
            
            content = "\\n".join(parts)
            content = _normalizar_texto(content)
        
        # === Images with OCR ===
        elif mime_type in ["image/png", "image/jpeg", "image/jpg", "image/webp", "image/tiff", "image/bmp"]:
            if ocr_ativado:
                print(f"Processando imagem com OCR: {filename}")
                content = _ocr_imagem_google_vision(file_bytes)
            else:
                print(f"Ignorando imagem (OCR desativado): {filename}")
        
        else:
            print(f"Tipo de arquivo não suportado: {mime_type} ({filename})")
    
    except Exception as e:
        print(f"Erro ao extrair texto de {filename}: {e}")
        import traceback
        traceback.print_exc()
    
    return content.strip()
