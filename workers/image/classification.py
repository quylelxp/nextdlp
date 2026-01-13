import os
from temporalio import activity
from sentence_transformers import SentenceTransformer, util
from PIL import Image
import torch

# Global cache
_clip_model = None
_clip_text_embeddings = None

@activity.defn
async def classify_image_type(image_path: str) -> dict:
    global _clip_model, _clip_text_embeddings

    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image file not found: {image_path}")

    # 1. Initialize model and cache text embeddings on first run
    if _clip_model is None:
        device = "cpu"
        if torch.backends.mps.is_available():
            device = "mps"
        elif torch.cuda.is_available():
            device = "cuda"
        
        activity.logger.info(f"Loading CLIP model on {device}...")
        _clip_model = SentenceTransformer('sentence-transformers/clip-ViT-B-32', device=device)
        
        # Pre-compute text embeddings for our fixed categories
        activity.logger.info("Computing text embeddings for ['A screenshot', 'A photo']...")
        _clip_text_embeddings = _clip_model.encode(['A screenshot', 'A photo'], convert_to_tensor=True)

    try:
        # 2. Encode image
        # Convert to RGB to handle PNGs with alpha channel (transparency) correctly
        image = Image.open(image_path).convert('RGB')
        
        # Encode
        img_emb = _clip_model.encode(image, convert_to_tensor=True)

        # 3. Compute cosine similarities
        # shape: [1, 2] corresponding to [1 image, 2 text prompts]
        cos_scores = util.cos_sim(img_emb, _clip_text_embeddings)
        
        screenshot_score = float(cos_scores[0][0])
        photo_score = float(cos_scores[0][1])
        
        return {
            "screenshot_score": screenshot_score,
            "photo_score": photo_score,
            "is_screenshot": screenshot_score > photo_score
        }
    except Exception as e:
        activity.logger.error(f"Error classifying image: {e}")
        # Return a fallback or re-raise. Re-raising allows Temporal to retry if it's transient, 
        # but if it's a bad image file, it might be better to return a failure result.
        # For now, let's re-raise to see errors in logs.
        raise e
