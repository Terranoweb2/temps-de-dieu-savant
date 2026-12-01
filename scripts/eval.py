"""Évalue un modèle (base ou base+LoRA) sur data/val.jsonl avec le vérificateur anti-invention.

Usage : python eval.py <chemin_adaptateur|base> [n]
"""
import os
import json
import re
import sys
from collections import Counter
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, str(Path(__file__).parent))
import rag  # noqa: E402
from gen_data import par_id, verifier  # noqa: E402  (charge le corpus sur CPU)

ROOT = Path.home() / "TempsDeDieu"
BASE = os.environ["TDD_MODELE_BASE_3B"]
cible = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 60

tok = AutoTokenizer.from_pretrained(BASE)
model = AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.bfloat16, device_map="cuda")
if cible != "base":
    from peft import PeftModel
    model = PeftModel.from_pretrained(model, cible)
model.eval()

lignes = [json.loads(l) for l in open(ROOT / "data/val.jsonl", encoding="utf-8")][:n]
stats, sorties = Counter(), []
for ex in lignes:
    msgs = ex["messages"][:2]
    user = msgs[1]["content"]
    # retrouve les passages du contexte à partir des références affichées
    refs = re.findall(r"^\[(\d+)\] (.+)$", user, flags=re.M)
    ps = []
    for _, ref in refs:
        d = next((d for d in rag._docs if d["ref"] == ref.strip()), None)
        if d:
            ps.append(d)
    ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True).to("cuda")
    with torch.no_grad():
        out = model.generate(**ids, max_new_tokens=700, do_sample=False, repetition_penalty=1.05)
    rep = tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()
    sans_src = "SOURCES : (aucune)" in user
    kind = "hors" if sans_src or "ne répondent pas" in ex["messages"][2]["content"] or "ne relève pas" in ex["messages"][2]["content"] else "x"
    raison = verifier(rep, ps, kind) if ps or kind == "hors" else None
    stats["ok" if raison is None else raison.split(":")[0]] += 1
    sorties.append({"question": user.split("QUESTION : ")[-1], "reponse": rep, "verif": raison})
    print(f"{len(sorties)}/{len(lignes)}", raison, flush=True)

nom = "base" if cible == "base" else Path(cible).name
json.dump(sorties, open(ROOT / f"data/eval_{nom}.json", "w"), ensure_ascii=False, indent=1)
print("\nRÉSULTAT", nom, dict(stats), f"conformes : {stats['ok']}/{len(lignes)}")
