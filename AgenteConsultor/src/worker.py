import os
import asyncio
from redis import Redis
from rq import Worker, Queue, Connection

redis_url = os.getenv('REDIS_URL', 'redis://localhost:6379')
redis_conn = Redis.from_url(redis_url)

# Função wrapper que chama o processamento assíncrono do bot
def process_message_task(instance_id: str, data: dict):
    from src.bot import process_incoming_message
    # Garante que as rotinas rodem num event loop adequado
    asyncio.run(process_incoming_message(instance_id, data))

if __name__ == '__main__':
    qs = ['whatsapp_tasks']
    with Connection(redis_conn):
        worker = Worker(list(map(Queue, qs)))
        worker.work()
