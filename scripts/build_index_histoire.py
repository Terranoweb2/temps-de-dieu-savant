"""Embeddings (encodeur multilingue) du corpus « histoire » (sîra, histoire, tafsir Ibn Kathîr, fiches) → corpus/histoire_emb.npy.
   --bible : même chose pour corpus/bible.jsonl → corpus/bible_emb.npy."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rag  # noqa: E402

ROOT = Path.home() / "TempsDeDieu"
NOM = "bible" if "--bible" in sys.argv else "histoire"
TEXTE = rag.texte_bible if NOM == "bible" else rag.texte_histoire
docs = [json.loads(l) for l in open(ROOT / f"corpus/{NOM}.jsonl", encoding="utf-8")]
ids = [d["id"] for d in docs]
deja = np.zeros((0, 1024), dtype=np.float16)
f_emb, f_ids = ROOT / f"corpus/{NOM}_emb.npy", ROOT / f"corpus/{NOM}_ids.json"
if f_emb.exists() and f_ids.exists() and "--tout" not in sys.argv:  # incrémental : seuls les nouveaux passages
    anciens = json.load(open(f_ids))
    n = 0
    while n < min(len(anciens), len(ids)) and anciens[n] == ids[n]:
        n += 1
    deja = np.load(f_emb)[:n]
docs_a_faire = docs[len(deja):]
print(len(deja), "passages déjà indexés,", len(docs_a_faire), "à calculer")
import os  # noqa: E402
rag._device = os.environ.get("TDD_DEVICE", rag._device)  # TDD_DEVICE=cpu si le GPU est occupé
m = rag.charger_modele()
neuf = m.encode([TEXTE(d) for d in docs_a_faire], batch_size=32, normalize_embeddings=True,
                show_progress_bar=False, convert_to_numpy=True) if docs_a_faire else np.zeros((0, 1024))
emb = np.concatenate([deja.astype(np.float32), neuf.astype(np.float32)])
np.save(ROOT / f"corpus/{NOM}_emb.npy", emb.astype(np.float16))
json.dump([d["id"] for d in docs], open(ROOT / f"corpus/{NOM}_ids.json", "w"))
print(f"index {NOM} :", emb.shape)
