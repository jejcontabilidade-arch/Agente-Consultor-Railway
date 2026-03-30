import os
from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# --- Evolution API (WhatsApp) ---
EVOLUTION_API_URL = os.getenv("EVOLUTION_API_URL")
EVOLUTION_API_KEY = os.getenv("EVOLUTION_API_KEY")
EVOLUTION_INSTANCE_NAME = os.getenv("EVOLUTION_INSTANCE_NAME")
WEBHOOK_URL = os.getenv("WEBHOOK_URL")

GOOGLE_DRIVE_FOLDER_IDS = [
    fid.strip()
    for fid in os.getenv("GOOGLE_DRIVE_FOLDER_IDS", "").split(",")
    if fid.strip()
]
# IDs de arquivos individuais do Drive (não pastas) — separados por vírgula
GOOGLE_DRIVE_FILE_IDS = [
    fid.strip()
    for fid in os.getenv("GOOGLE_DRIVE_FILE_IDS", "").split(",")
    if fid.strip()
]
GOOGLE_CREDENTIALS_PATH = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "credentials.json")

# --- OCR ---
OCR_ATIVADO = os.getenv("OCR_ATIVADO", "1") == "1"
OCR_MAX_PAGINAS = int(os.getenv("OCR_MAX_PAGINAS", "999"))  # sem limite prático
OCR_DPI = int(os.getenv("OCR_DPI", "200"))
OCR_WORKERS = int(os.getenv("OCR_WORKERS", "8"))  # workers paralelos

# --- Chunking / Embeddings ---
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "120"))
MAX_CHUNK_CHARS = int(os.getenv("MAX_CHUNK_CHARS", "4000"))
EMBED_BATCH_SIZE = int(os.getenv("EMBED_BATCH_SIZE", "48"))

# --- Persistência do índice ---
VECTOR_STORE_PATH = os.getenv("VECTOR_STORE_PATH", "faiss_index")
INDEX_META_FILENAME = os.getenv("INDEX_META_FILENAME", "index_meta.json")

# --- Voz (OpenAI TTS) ---
TTS_ATIVADO = os.getenv("TTS_ATIVADO", "1") == "1"
TTS_VOICE = os.getenv("TTS_VOICE", "alloy")
TTS_MODEL = os.getenv("TTS_MODEL", "tts-1")

# --- Teste (Desenvolvedor) ---
TEST_USER_ID = os.getenv("TEST_USER_ID")
