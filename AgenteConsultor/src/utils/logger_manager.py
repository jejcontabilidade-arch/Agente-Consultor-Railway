import logging
import os
from datetime import datetime
from collections import deque

# Deque para manter os últimos 100 logs na memória para a UI
logs_queue = deque(maxlen=100)

class UIHandler(logging.Handler):
    def emit(self, record):
        log_entry = self.format(record)
        logs_queue.append(log_entry)

def setup_logger(name="jota_bot"):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    
    # Formato do log
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    
    # Handler de Console
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # Handler da UI (Memória)
    ui_handler = UIHandler()
    ui_handler.setFormatter(formatter)
    logger.addHandler(ui_handler)
    
    # Handler de Arquivo
    log_dir = "logs"
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
        
    file_handler = logging.FileHandler(f"logs/bot_{datetime.now().strftime('%Y%m%d')}.log", encoding='utf-8')
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    return logger

def get_recent_logs():
    return list(logs_queue)

logger = setup_logger()
