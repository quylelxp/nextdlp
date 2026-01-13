import ollama
import numpy as np
from scipy.spatial.distance import cosine
from temporalio import activity
from ..types import HotspotFilterInput


# Global cache for rule embeddings (initialized once per worker)
EMBED_MODEL = "nomic-embed-text"
RULES_VECTORS = {}


def initialize_rule_embeddings(rules_dict: dict[str, list[str]]):
    """
    Pre-embed security rules for fast semantic matching.
    Called once when the activity is first loaded.
    """
    global RULES_VECTORS

    if RULES_VECTORS:  # Already initialized
        return

    for category, phrases in rules_dict.items():
        if not phrases:
            continue
        try:
            # Embed all phrases in the category
            response = ollama.embed(model=EMBED_MODEL, input=phrases)
            # Average embeddings to create a "concept vector" for this category
            RULES_VECTORS[category] = np.mean(response["embeddings"], axis=0)
        except Exception as e:
            activity.logger.warning(f"Failed to embed category {category}: {str(e)}")

    activity.logger.info(f"Initialized {len(RULES_VECTORS)} rule category embeddings")


@activity.defn
async def filter_hotspot(input: HotspotFilterInput) -> str:
    """
    Extract security hotspots from text using semantic similarity.

    Returns:
        Concatenated hotspot chunks or empty string if no matches found.
    """
    # Initialize embeddings if not already done
    initialize_rule_embeddings(input.blocked_rules)

    if not RULES_VECTORS:
        activity.logger.warning("No rule vectors available, returning full content")
        # Fallback: return full content
        with open(input.content_path, "r", encoding="utf-8") as f:
            return f.read()

    # Read content from file
    try:
        with open(input.content_path, "r", encoding="utf-8") as f:
            text_content = f.read()
    except Exception as e:
        activity.logger.error(f"Failed to read content file: {str(e)}")
        return ""

    # Split into chunks (handle both paragraphs and single lines for CSV/code)
    raw_chunks = text_content.replace("\r\n", "\n").split("\n")
    hotspots = []

    current_chunk = ""
    for line in raw_chunks:
        line = line.strip()
        if not line:
            if current_chunk:
                # Process current accumulated chunk
                if _is_hotspot(current_chunk, input.threshold):
                    hotspots.append(current_chunk)
                current_chunk = ""
            continue

        # If line is very long, process it separately or split it
        if len(line) > 1000:
            # First, process what we have
            if current_chunk:
                if _is_hotspot(current_chunk, input.threshold):
                    hotspots.append(current_chunk)
                current_chunk = ""

            # Then process the long line in smaller sub-chunks
            # (e.g., 800 chars each to stay safe for embeddings)
            for i in range(0, len(line), 800):
                sub_chunk = line[i : i + 800]
                if len(sub_chunk) < 20:
                    continue
                if _is_hotspot(sub_chunk, input.threshold):
                    hotspots.append(sub_chunk)
        else:
            # Accumulate lines into decent sized chunks (~500 chars)
            if len(current_chunk) + len(line) < 500:
                current_chunk += "\n" + line if current_chunk else line
            else:
                # Process accumulated chunk
                if _is_hotspot(current_chunk, input.threshold):
                    hotspots.append(current_chunk)
                current_chunk = line

    # Process final chunk
    if current_chunk:
        if _is_hotspot(current_chunk, input.threshold):
            hotspots.append(current_chunk)

    result = "\n\n".join(hotspots)
    activity.logger.info(
        f"Found {len(hotspots)} hotspot chunks (threshold: {input.threshold})"
    )

    return result


def _is_hotspot(text: str, threshold: float) -> bool:
    """
    Check if a text chunk matches any security rule category.
    """
    try:
        # Embed the chunk
        chunk_embedding = ollama.embed(model=EMBED_MODEL, input=text)["embeddings"][0]

        # Check similarity against all rule categories
        for category, rule_vec in RULES_VECTORS.items():
            similarity = 1 - cosine(chunk_embedding, rule_vec)
            if similarity > threshold:
                return True

        return False
    except Exception as e:
        activity.logger.warning(f"Embedding error for chunk: {str(e)}")
        # On error, include the chunk to be safe
        return True
