import os
from openai import OpenAI
from src.config import OPENAI_API_KEY
from src.utils.config_manager import config_manager


client = OpenAI(api_key=OPENAI_API_KEY)

def text_to_speech(text: str, output_path: str = "response.ogg") -> str:
    """Convert text to speech using OpenAI TTS and save as an OGG file (recommended for Telegram)."""
    tts_model = config_manager.get("TTS_MODEL", "tts-1")
    tts_voice = config_manager.get("TTS_VOICE", "alloy")
    
    response = client.audio.speech.create(
        model=tts_model,
        voice=tts_voice,
        input=text
    )
    
    # Telegram recommends OGG/OPUS for voice messages
    response.stream_to_file(output_path)
    return output_path
