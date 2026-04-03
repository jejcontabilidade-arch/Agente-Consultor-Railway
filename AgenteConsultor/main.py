import uvicorn
import os
import sys

# Adiciona o diretório atual ao sys.path para evitar erros de importação
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.utils.logger_manager import logger

def run_bot():
    """
    Inicia o servidor FastAPI que contém o Webhook e o Dashboard,
    e também sobe o processo do Node (wpp-manager) em background.
    """
    logger.info("Iniciando Sistema JOTA Profissional...")
    
    # Garante que as tabelas SQLite existem para TODAS as instâncias
    from src.instances_db import get_all_instances, create_instance
    from src.database import init_db
    try:
        insts = get_all_instances()
        if not insts:
            # Se não há instâncias, cria a master (1) pra evitar crash.
            create_instance("Condomínio Master")
            insts = get_all_instances()
        for i in insts:
            init_db(i["id"])
        logger.info(f"✅ DBs inicializados para {len(insts)} instância(s).")
    except Exception as e:
        logger.error(f"⚠️ Erro ao inicializar DBs de instâncias: {e}")
        
    # 1. Iniciar servidor Node (WPP-Manager / Baileys) silenciosamente no background
    node_process = None
    node_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wpp-manager")
    
    if os.path.exists(os.path.join(node_dir, "server.js")):
        import subprocess
        logger.info("⚡ Iniciando motor WhatsApp Nativo (wpp-manager) Node.js...")
        try:
            node_log_file = open(os.path.join(node_dir, "node.log"), "w")
            node_process = subprocess.Popen(
                ["node", "server.js"],
                cwd=node_dir,
                stdout=node_log_file,
                stderr=node_log_file,
                shell=True
            )
            logger.info("✅ Motor WPP-Manager rodando em background (porta 8080).")
        except Exception as e:
            logger.error(f"⚠️ Erro ao tentar iniciar node server.js: {e}")
            logger.info("Lembre-se de rodar 'npm install' dentro da pasta wpp-manager caso não tenha feito.")

    # 2. Configurações do servidor Python
    host = "0.0.0.0"
    port = 5001
    
    logger.info(f"Dashboard disponível em: http://localhost:{port}")
    logger.info(f"Webhook aguardando em: http://localhost:{port}/webhook")
    
    # 3. Roda o servidor uvicorn
    try:
        uvicorn.run("src.webhook:app", host=host, port=port, reload=False)
    finally:
        # Quando o uvicorn fechar (Ctrl+C), nós encerramos o nó também para limpar a memória
        if node_process:
            logger.info("🛑 Encerrando WPP-Manager (Node)...")
            try:
                # No Windows usamos kill p/ fechar a shell tree toda se chamarmos com shell=True, 
                # mas terminal normal vai usar terminate.
                import signal
                node_process.terminate()
            except:
                pass


if __name__ == "__main__":
    try:
        run_bot()
    except KeyboardInterrupt:
        logger.info("Sistema encerrado pelo usuário.")
    except Exception as e:
        logger.error(f"Erro crítico ao iniciar o sistema: {e}")
