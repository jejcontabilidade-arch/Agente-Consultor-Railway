import sys
import os
from fastapi import FastAPI, Request
import traceback
from fastapi.responses import JSONResponse

sys.path.append(os.path.abspath("."))
from src.webhook import app

@app.middleware("http")
async def catch_exceptions_middleware(request: Request, call_next):
    try:
        return await call_next(request)
    except Exception as e:
        err = traceback.format_exc()
        return JSONResponse(status_code=500, content={"error": err})

import uvicorn
if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=5002)
