import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.drive_loader import load_single_local_file
from src.api.dashboard_api import _run_reindex_single, _process_upload_sync

print("==================================================")
print("--- TESTE 1: UPLOAD DE ARQUIVO LOCAL (.md) ---")
print("==================================================")
file_path = r"C:\Users\jejco\Downloads\Documento de Referência para Sistema RAG_ Ata da Assembleia Geral Ordinária do Edifício Real Paris.md"
filename = os.path.basename(file_path)

if not os.path.exists(file_path):
    print(f"Arquivo não existe: {file_path}")
else:
    print(f"Iniciando processamento interno de: {filename}")
    try:
        print("-> Testando drive_loader.load_single_local_file")
        doc = load_single_local_file(file_path, filename, "text/markdown")
        if doc is None:
            print("❌ Falhou ao ler conteúdo (retornou None)")
        else:
            print(f"✔ Sucesso na extração - {len(doc.page_content)} caracteres.")
            print("Amostra do conteúdo:")
            print(doc.page_content[:200].replace('\n', ' ') + "...")
        
        print("\n-> Testando fluxo completo dashboard_api._process_upload_sync")
        resultado = _process_upload_sync(file_path, filename, "text/markdown")
        print(f"Resultado final Upload: {resultado}")
    except Exception as e:
        import traceback
        traceback.print_exc()

print("\n==================================================")
print("--- TESTE 2: IMPORTAÇÃO DO GOOGLE DRIVE (.md) ---")
print("==================================================")
drive_id = "1TC1QTqVGO5FXzVCIWFsnmKp2ctdZ1Txx"
print(f"Solicitando indexação do ID: {drive_id}")
try:
    _run_reindex_single(drive_id)
    from src.api.dashboard_api import _single_status
    print(f"Resultado Final Drive:\n{_single_status.get('last_result', 'sem output')}")
except Exception as e:
    import traceback
    traceback.print_exc()

print("==================================================")
print("TESTES CONCLUÍDOS")
print("==================================================")
