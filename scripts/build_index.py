"""Calcule les embeddings (encodeur multilingue) de chaque passage du corpus (recherche sémantique FR/AR)."""
import os
import json
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path.home() / "TempsDeDieu"
docs = [json.loads(l) for l in open(ROOT / "corpus/corpus.jsonl", encoding="utf-8")]


def texte_recherche(d):
    if d["type"] == "coran":
        return f"{d['ref']}. {d['text_fr']} {d.get('tafsir_fr', '')[:800]}"
    return f"{d.get('titre', '')} {d['text_fr']}"[:2000]


m = SentenceTransformer(os.environ["TDD_ENCODEUR"], device="cuda")
m.max_seq_length = 512
emb = m.encode([texte_recherche(d) for d in docs], batch_size=64, normalize_embeddings=True,
               show_progress_bar=True, convert_to_numpy=True)
np.save(ROOT / "corpus/embeddings.npy", emb.astype(np.float16))
json.dump([d["id"] for d in docs], open(ROOT / "corpus/ids.json", "w"))
print("index:", emb.shape)
