from sentence_transformers import SentenceTransformer, util
import numpy as np
import torch

def test_similarity(threshold=0.3):
    device = "cpu"
    if torch.backends.mps.is_available():
        device = "mps"
    elif torch.cuda.is_available():
        device = "cuda"

    print(f"Loading model on {device}...")
    model = SentenceTransformer('all-MiniLM-L6-v2', device=device)

    # 1. New set of blocked rules (Flattened from workflow.py)
    blocked_rules = [
        "human", "face",
        "national identity card", "passport document", "driver license", "social security card", "birth certificate",
        "credit card", "debit card", "bank statement", "payroll slip", "invoice",
        "confidential watermark", "internal use only", "proprietary information", "trade secret",
        "source code", "git repository", "ide screenshot", "console log", "api key", "json configuration",
        "network topology", "infrastructure diagram", "server rack photo",
        "whiteboard brainstorm", "post-it note with password",
        "harassment", "weapon", "explicit content"
    ]

    # 2. Test Cases (Simulated Florence-2 Output)
    test_cases = [
        (["screenshot", "text", "software", "computer code"], "Source Code Screenshot"),
        (["credit card", "plastic card"], "Credit Card"),
        (["face", "person", "man"], "Person Face"),
        (["cat", "animal", "pet"], "Cat"),
        (["whiteboard", "writing", "office"], "Whiteboard"),
        (["invoice", "receipt", "document"], "Invoice"),
        (["landscape", "mountain", "nature"], "Nature Landscape"),
        (["id card", "identification"], "ID Card")
    ]

    print(f"\n--- Testing Threshold: {threshold} ---")
    
    rule_embeddings = model.encode(blocked_rules, convert_to_tensor=True)

    for labels, desc in test_cases:
        label_embeddings = model.encode(labels, convert_to_tensor=True)
        cosine_scores = util.cos_sim(label_embeddings, rule_embeddings)
        max_score = np.max(cosine_scores.cpu().numpy())
        
        is_suspicious = float(max_score) >= threshold
        status = "SUSPICIOUS" if is_suspicious else "CLEAN"
        print(f"[{status}] {desc:<20} | Max Score: {max_score:.4f} | Labels: {labels}")

if __name__ == "__main__":
    test_similarity(threshold=0.60)
