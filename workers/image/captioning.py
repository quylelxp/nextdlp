import os
import httpx
from temporalio import activity

@activity.defn
async def detailed_caption(path: str) -> str:
    # Call the florence2 inference service at http://localhost:21301
    url = "http://localhost:21301/more_detailed_caption"
    
    if not os.path.exists(path):
        raise FileNotFoundError(f"File not found: {path}")

    async with httpx.AsyncClient(timeout=60.0) as client:
        with open(path, "rb") as f:
            files = {"file": f}
            response = await client.post(url, files=files)
            response.raise_for_status()
            
            result = response.json()
            print(f"detailed_caption result: {result}")
            return result
