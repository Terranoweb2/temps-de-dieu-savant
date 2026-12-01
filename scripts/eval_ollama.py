"""Test anti-invention du modèle installé dans Ollama, sur data/val.jsonl."""
import json, re, sys
from collections import Counter
from pathlib import Path
import requests
sys.path.insert(0, str(Path(__file__).parent))
import rag  # noqa
from gen_data import verifier  # noqa
from citations import controler_texte  # noqa
ROOT = Path.home() / "TempsDeDieu"
modele = sys.argv[1] if len(sys.argv) > 1 else "temps-de-dieu"
PAR_REF = {}
for d in rag._docs:
    PAR_REF.setdefault(d["ref"], d)
lignes = [json.loads(l) for l in open(ROOT / "data/val.jsonl", encoding="utf-8")]
stats, sorties = Counter(), []
for ex in lignes:
    msgs = ex["messages"][:2]; user = msgs[1]["content"]
    ps = [PAR_REF[r.strip()] for _, r in re.findall(r"^\[(\d+)\] (.+)$", user, flags=re.M) if r.strip() in PAR_REF]
    r = requests.post("http://127.0.0.1:11434/api/chat", json={"model": modele, "messages": msgs, "stream": False,
        "options": {"temperature": 0, "seed": 1447, "num_ctx": 8192, "num_predict": 1200}}, timeout=600).json()
    brut = r["message"]["content"].strip()
    rep, journal = controler_texte(brut, ps, user.split("QUESTION : ")[-1])
    for j in journal: stats["corr:" + j] += 1
    attendu = ex["messages"][2]["content"]
    kind = "hors" if ("SOURCES : (aucune)" in user or "ne répondent pas" in attendu or "ne relève pas" in attendu) else "x"
    raison = verifier(rep, ps, kind) if (ps or kind == "hors") else None
    stats["ok" if raison is None else raison.split(":")[0]] += 1
    sorties.append({"question": user.split("QUESTION : ")[-1], "brut": brut, "reponse": rep, "journal": journal, "attendu": attendu, "verif": raison})
json.dump(sorties, open(ROOT / f"data/eval_{modele.replace(':','_').replace('/','_')}.json", "w"), ensure_ascii=False, indent=1)
print("RÉSULTAT", modele, dict(stats), f"conformes : {stats['ok']}/{len(lignes)}")
