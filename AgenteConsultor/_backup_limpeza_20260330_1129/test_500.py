import sys
import asyncio
from fastapi import Request

# Mock request class
class MockRequest:
    def __init__(self, filename):
        self._filename = filename
        
    async def form(self):
        class MockFile:
            filename = self._filename
            content_type = "application/json"
            async def read(self):
                return b'{"hello": "world"}'
        return {"file": MockFile()}
        
    @property
    def headers(self):
        return {"authorization": "Bearer asdf"}

async def run_test():
    try:
        from src.api.dashboard_api import api_upload
        req = MockRequest("test_livro_razao.json")
        res = await api_upload(req)
        print("RESULT:")
        print(res)
    except Exception as e:
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    # Mock require_auth
    import src.api.dashboard_api
    src.api.dashboard_api.require_auth = lambda r: True
    
    asyncio.run(run_test())
