"""
Geração e validação de tokens JWT para o painel administrativo.
- Expiração padrão: 8 horas
- Segredo definido via env JWT_SECRET (gera um aleatório se não existir)
"""
import os
import secrets
from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
from typing import Optional, Dict

ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 8

# Lê ou gera um segredo persistente
_SECRET_FILE = os.path.join(os.path.dirname(__file__), "..", "..", "panel_jwt_secret.key")


def _get_secret() -> str:
    env_secret = os.getenv("PANEL_JWT_SECRET")
    if env_secret:
        return env_secret
    if os.path.exists(_SECRET_FILE):
        with open(_SECRET_FILE, "r") as f:
            return f.read().strip()
    # Gera e persiste
    secret = secrets.token_hex(32)
    with open(_SECRET_FILE, "w") as f:
        f.write(secret)
    return secret


SECRET_KEY = _get_secret()


def create_token(user_id: int, username: str, role: str) -> str:
    """Gera um token JWT com duração de TOKEN_EXPIRE_HOURS horas."""
    expire = datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "exp": expire
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[Dict]:
    """Valida e decodifica um token. Retorna payload ou None se inválido/expirado."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return None
