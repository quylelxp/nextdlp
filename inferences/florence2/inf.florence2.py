from fastapi import FastAPI, File, UploadFile
from PIL import Image
import torch
from transformers import AutoProcessor, AutoModelForCausalLM
import io
import uvicorn
import time

app = FastAPI(title="Florence-2 Inference Service (Optimized)")

# Load model and processor
if torch.cuda.is_available():
    device = "cuda:0"
    torch_dtype = torch.float16
elif torch.backends.mps.is_available():
    device = "mps"
    torch_dtype = torch.float16
else:
    device = "cpu"
    torch_dtype = torch.float32

# Switch to the base model for maximum speed (Microsoft recommends base for real-time)
model_id = "microsoft/Florence-2-base-ft"
print(f"Loading optimized model {model_id} on {device}...")

model = (
    AutoModelForCausalLM.from_pretrained(
        model_id, torch_dtype=torch_dtype, trust_remote_code=True
    )
    .to(device)
    .eval()
)
processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True)


def run_florence2(image: Image.Image, task_prompt: str, text_input: str = ""):
    start_time = time.time()

    if image.mode != "RGB":
        image = image.convert("RGB")

    prompt = task_prompt + text_input
    inputs = processor(text=prompt, images=image, return_tensors="pt")

    # Move to device and ensure input_ids stay as Long
    inputs = {
        k: v.to(device) if k == "input_ids" else v.to(device, torch_dtype)
        for k, v in inputs.items()
    }

    with torch.inference_mode():
        generated_ids = model.generate(
            **inputs,
            max_new_tokens=512,
            num_beams=1,
            do_sample=False,
            use_cache=True,
            early_stopping=False,
        )

    generated_text = processor.batch_decode(generated_ids, skip_special_tokens=False)[0]
    parsed_answer = processor.post_process_generation(
        generated_text, task=task_prompt, image_size=(image.width, image.height)
    )

    elapsed = time.time() - start_time
    print(f"Inference [{task_prompt}]: {elapsed:.3f}s")

    return parsed_answer[task_prompt]


@app.post("/dense_region_caption")
async def dense_region_caption(file: UploadFile = File(...)):
    contents = await file.read()
    image = Image.open(io.BytesIO(contents))
    return run_florence2(image, "<DENSE_REGION_CAPTION>")


@app.post("/more_detailed_caption")
async def more_detailed_caption(file: UploadFile = File(...)):
    contents = await file.read()
    image = Image.open(io.BytesIO(contents))
    return run_florence2(image, "<MORE_DETAILED_CAPTION>")


@app.get("/health")
async def health():
    return {"status": "ok", "model": model_id, "device": device}


if __name__ == "__main__":
    # Use single worker for GPU/MPS models
    uvicorn.run(app, host="0.0.0.0", port=21301, workers=1)
