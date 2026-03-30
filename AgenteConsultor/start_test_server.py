import sys
import uvicorn
from src.webhook import app

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=5007)
