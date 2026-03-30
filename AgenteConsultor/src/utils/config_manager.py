import os
from dotenv import set_key, load_dotenv

class ConfigManager:
    def __init__(self, env_path=".env"):
        self.env_path = env_path
        load_dotenv(self.env_path)

    def get(self, key, default=None):
        return os.getenv(key, default)

    def set(self, key, value):
        """Atualiza o .env SEM adicionar aspas e recarrega as variaveis de ambiente."""
        # quote_mode="never" garante que nenhum valor seja salvo com aspas
        set_key(self.env_path, key, str(value), quote_mode="never")
        os.environ[key] = str(value)
        return True

    def get_all_configs(self):
        """Retorna todas as variaveis relevantes para a UI, sem aspas nos valores."""
        configs = {}
        with open(self.env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n\r")
                if "=" in line and not line.startswith("#") and line.strip():
                    k, v = line.strip().split("=", 1)
                    k = k.strip()
                    v = v.strip()
                    # Remove aspas simples ou duplas caso existam
                    if (v.startswith('"') and v.endswith('"')) or \
                       (v.startswith("'") and v.endswith("'")):
                        v = v[1:-1]
                    configs[k] = v
        return configs

config_manager = ConfigManager()
