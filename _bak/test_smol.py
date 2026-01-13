import base64
import json
import httpx
import asyncio

async def test_model():
    # Use a dummy small image (1x1 transparent png) or a real path if available
    # For now, I'll use a placeholder base64 to see if it accepts it.
    # Actually, better to use the file the user might have used or just a dummy.
    
    # Simple small PNG (1x1 red dot)
    image_data = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    
    print("Testing smollm2:1.7b with an image...")
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "http://localhost:11434/api/generate",
                json={
                    "source": "moondream",
                    "prompt": "Describe this image.",
                    "images": [image_data],
                    "stream": False
                },
                timeout=30.0
            )
            response.raise_for_status()
            print("Response:", response.json().get("response"))
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(test_model())
