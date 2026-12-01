"""Compare l'élève (Temps de DIEU Savant 9B) au professeur sur 60 questions sensibles jamais vues (a_relire.jsonl).

Mesures par réponse : citations « » (≥ 15 caractères), part retrouvée mot pour mot dans les SOURCES,
renvois [n] hors des sources fournies, longueur, temps.
"""
import json, re, sys, time, unicodedata, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELE = sys.argv[1] if len(sys.argv) > 1 else "temps-de-dieu-savant:9b-v1"
SORTIE = ROOT / (sys.argv[2] if len(sys.argv) > 2 else "data/distill/eval_eleve.jsonl")


def norm(t):
    t = unicodedata.normalize("NFKC", t).lower()
    t = re.sub(r"[ًٌٍَُِّْٰـ]", "", t)
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"[«»\"'.,;:!?()\[\]…\-–—]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def final(rep):
    return rep.split("</think>")[-1].strip()


def mesurer(rep, sources):
    src = norm(sources)
    nb_src = len(re.findall(r"^\[(\d+)\]", sources, re.M))
    cites = [c for c in re.findall(r"«([^»]{15,})»", rep)]
    ok = 0
    for c in cites:
        morceaux = [norm(m) for m in re.split(r"\[…\]|\[\.\.\.\]|…|\.\.\.", c)]
        morceaux = [m for m in morceaux if len(m) >= 8]
        if morceaux and all(m in src for m in morceaux):
            ok += 1
    refs = [int(n) for n in re.findall(r"\[(\d+)\]", rep)]
    hors = sum(1 for n in refs if n < 1 or n > nb_src)
    return {"citations": len(cites), "exactes": ok, "renvois": len(refs), "hors": hors, "mots": len(rep.split())}


def demander(msgs):
    corps = json.dumps({"model": MODELE, "messages": msgs, "stream": False, "think": True,
                        "keep_alive": "30m", "options": {"num_ctx": 16384}}).encode()
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat", corps, {"Content-Type": "application/json"})
    t = time.time()
    d = json.load(urllib.request.urlopen(req, timeout=900))
    return d["message"]["content"], time.time() - t


fait = set()
if SORTIE.exists():
    fait = {json.loads(l)["i"] for l in open(SORTIE)}
with open(SORTIE, "a") as f:
    import random
    lignes = list(enumerate(open(ROOT / "data/distill/a_relire.jsonl")))  # jamais vues à l'entraînement
    random.Random(7).shuffle(lignes)
    for i, l in lignes[:60]:
        if i in fait:
            continue
        m = json.loads(l)["messages"]
        sources = m[1]["content"]
        prof = final(m[-1]["content"])
        try:
            rep, dt = demander(m[:-1])
        except Exception as e:
            print(i, "ERREUR", e, flush=True)
            continue
        r = {"i": i, "question": sources.split("QUESTION :")[-1].strip(), "temps": round(dt, 1),
             "eleve": mesurer(rep, sources), "prof": mesurer(prof, sources), "reponse": rep, "reponse_prof": prof}
        f.write(json.dumps(r, ensure_ascii=False) + "\n"); f.flush()
        print(i, r["temps"], "s", "élève", r["eleve"], "prof", r["prof"], flush=True)
