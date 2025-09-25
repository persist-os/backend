from .base import call_convex_api
from typing import Union, List, Optional

async def generate_embedding(text: str):
    path = f"api/vector-search/generate-embedding"
    response = await call_convex_api(path, method="POST", args={"text": text})
    return response

