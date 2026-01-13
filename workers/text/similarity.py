import os
from temporalio import activity
from ..types import (
    SimilarityCheckInput,
)

# Global model and cache for similarity checks
_similarity_model = None
_rule_embedding_cache = {}

@activity.defn
async def check_similarity(input: SimilarityCheckInput) -> dict:
    global _similarity_model, _rule_embedding_cache
    
    labels = input.labels
    blocked_rules = input.blocked_rules
    threshold = input.threshold

    result = {
        "is_suspicious": False,
        "max_score": 0.0,
        "matched_labels": []
    }

    if not labels or not blocked_rules:
        return result
    
    try:
        from sentence_transformers import SentenceTransformer, util
        import numpy as np
        import torch
        import hashlib
        
        # 1. Lazy load the model on first use
        if _similarity_model is None:
            device = "cpu"
            if torch.backends.mps.is_available():
                device = "mps"
            elif torch.cuda.is_available():
                device = "cuda"
            
            activity.logger.info(f"Loading similarity model on {device}...")
            _similarity_model = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', device=device)
            
        # 2. Check cache for rule embeddings
        rules_key = hashlib.md5("".join(sorted(blocked_rules)).encode()).hexdigest()
        if rules_key in _rule_embedding_cache:
            rule_embeddings = _rule_embedding_cache[rules_key]
        else:
            activity.logger.info("Computing new rule embeddings cache...")
            rule_embeddings = _similarity_model.encode(blocked_rules, convert_to_tensor=True)
            _rule_embedding_cache[rules_key] = rule_embeddings
            
        # 3. Encode labels
        label_embeddings = _similarity_model.encode(labels, convert_to_tensor=True)
        
        # 4. Compute similarity
        # cosine_scores shape: [num_labels, num_rules]
        cosine_scores = util.cos_sim(label_embeddings, rule_embeddings)
        
        # Find max score and best matches
        max_score = float(np.max(cosine_scores.cpu().numpy()))
        
        matched_details = []
        if max_score >= threshold:
            # Find which labels crossed the threshold
            # Iterate over each label's max score against any rule
            scores_np = cosine_scores.cpu().numpy()
            for i, label in enumerate(labels):
                label_max_score = float(np.max(scores_np[i]))
                if label_max_score >= threshold:
                    # Find which rule matched best for this label
                    best_rule_idx = np.argmax(scores_np[i])
                    best_rule = blocked_rules[best_rule_idx]
                    matched_details.append(f"'{label}' matched '{best_rule}': {label_max_score:.2f}")

        return {
            "is_suspicious": max_score >= threshold,
            "max_score": max_score,
            "matched_labels": matched_details
        }

    except Exception as e:
        activity.logger.error(f"Error in check_similarity: {e}")
        # Fallback to simple string matching
        matched = []
        for label in labels:
            for rule in blocked_rules:
                if rule.lower() in label.lower():
                    matched.append(f"{label} (substring match '{rule}')")
        
        return {
            "is_suspicious": len(matched) > 0,
            "max_score": 1.0 if matched else 0.0,
            "matched_labels": matched
        }
