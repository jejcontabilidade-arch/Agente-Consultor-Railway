import asyncio
from starlette.concurrency import run_in_threadpool

def my_sync_func():
    return {"status": "ok", "message": "funcionou"}

async def main():
    ret = await run_in_threadpool(my_sync_func)
    print("Retorno do threadpool:", ret)

asyncio.run(main())
