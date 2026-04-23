import os
import asyncio
from redis import Redis
import sys
import multiprocessing

if sys.platform == "win32":
    # RQ attempts to explicitly request 'fork' which crashes on Windows.
    original_get_context = multiprocessing.get_context
    def patched_get_context(method=None):
        if method == 'fork':
            method = 'spawn'
        return original_get_context(method)
    multiprocessing.get_context = patched_get_context

from rq import Worker, Queue

redis_url = os.getenv('REDIS_URL', 'redis://localhost:6379')
redis_conn = Redis.from_url(redis_url)

# Função wrapper que chama o processamento assíncrono do bot
def process_message_task(instance_id: str, data: dict):
    from src.bot import process_incoming_message
    # Garante que as rotinas rodem num event loop adequado
    asyncio.run(process_incoming_message(instance_id, data))

if __name__ == '__main__':
    qs = ['whatsapp_tasks']
    queues = [Queue(name, connection=redis_conn) for name in qs]
    worker = Worker(queues, connection=redis_conn)
    worker.work()
