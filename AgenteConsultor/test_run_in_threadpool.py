import sys
import asyncio
from starlette.concurrency import run_in_threadpool

sys.path.append(r"c:\Users\jejco\Desktop\Agente JOTA\AgenteConsultor")
from src.api.dashboard_api import _process_upload_sync

async def main():
    file_path = r"c:\Users\jejco\Desktop\Agente JOTA\AgenteConsultor\faiss_index\uploads\Documento de Referência para Sistema RAG_ Ata da Assembleia Geral Ordinária do Edifício Real Paris.md"
    filename = "Documento de Referência para Sistema RAG_ Ata da Assembleia Geral Ordinária do Edifício Real Paris.md"
    mime = "text/markdown"
    print("Iniciando run_in_threadpool...")
    ret = await run_in_threadpool(_process_upload_sync, file_path, filename, mime)
    print("FINISHED!")
    print("VALOR RETORNADO PELO THREADPOOL:", ret)

asyncio.run(main())
