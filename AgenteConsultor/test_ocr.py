import sys

print("--- Testando Dependencias de OCR ---")

try:
    import docling
    print("Docling importado com sucesso!")
except Exception as e:
    print(f"Erro no Docling: {e}")

try:
    import easyocr
    print("EasyOCR importado com sucesso!")
except Exception as e:
    print(f"Erro no EasyOCR: {e}")

try:
    import fitz
    print("PyMuPDF (fitz) importado com sucesso!")
except Exception as e:
    print(f"Erro no PyMuPDF: {e}")

print("---------------------------------")
