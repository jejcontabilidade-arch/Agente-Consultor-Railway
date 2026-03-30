import uvicorn
import os
import sys

# Adiciona o diretório atual ao sys.path para evitar erros de importação
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.utils.logger_manager import logger

def run_bot():
    """
    Inicia o servidor FastAPI que contém o Webhook e o Dashboard.
    """
    logger.info("Iniciando Sistema JOTA Profissional...")
    
    # Configurações do servidor
    host = "0.0.0.0"
    port = 5000
    
    logger.info(f"Dashboard disponível em: http://localhost:{port}")
    logger.info(f"Webhook aguardando em: http://localhost:{port}/webhook")
    
    # Roda o servidor uvicorn
    # reload=True ajuda no desenvolvimento, mas pode ser desativado em produção
    uvicorn.run("src.webhook:app", host=host, port=port, reload=False)

if __name__ == "__main__":
    try:
        run_bot()
    except KeyboardInterrupt:
        logger.info("Sistema encerrado pelo usuário.")
    except Exception as e:
        logger.error(f"Erro crítico ao iniciar o sistema: {e}")
