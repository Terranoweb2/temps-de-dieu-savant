"""Étape 3 (DPO) : l'élève répond à des questions dont la réponse vérifiée du professeur est connue.

Paire créée quand l'élève met entre « » un texte absent mot pour mot des SOURCES ou renvoie à une source [n]
inexistante : chosen = réponse vérifiée du professeur, rejected = réponse fautive de l'élève.
Sortie brute : data/dpo/eleve.jsonl ; paires : data/dpo/paires.jsonl (python3 scripts/dpo_gen.py paires).
"""
import json, random, re, sys, unicodedata, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data/dpo"
D.mkdir(exist_ok=True)
MODELE = "temps-de-dieu-savant:9b-v1"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 500
MAX_CAR = 16000  # prompt + réponse du professeur (≈ 5 000 tokens) : tient en DPO sur 16 Go


def norm(t):
    t = unicodedata.normalize("NFKC", t).lower()
    t = re.sub(r"[ًٌٍَُِّْٰـ]", "", t)
    t = t.replace("’", "'").replace("‘", "'")
    t = re.sub(r"[«»\"'.,;:!?()\[\]…\-–—“”]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def fautes(rep, sources):
    """Citations « » non retrouvées mot pour mot + renvois hors des sources."""
    rep = rep.split("</think>")[-1]
    src = norm(sources)
    nb = len(re.findall(r"^\[(\d+)\]", sources, re.M))
    mauvaises = []
    for c in re.findall(r"«([^»]{4,})»", rep):
        ms = [norm(m) for m in re.split(r"\[…\]|\[\.\.\.\]|…|\.\.\.", c)]
        ms = [m for m in ms if m]
        if not ms or not all(m in src for m in ms):
            mauvaises.append(c.strip())
    hors = [n for n in map(int, re.findall(r"\[(\d+)\]", rep)) if n < 1 or n > nb]
    return mauvaises, hors


def exemples():
    L = [json.loads(l)["messages"] for l in open(ROOT / "data/distill/train_soup.jsonl")]
    L = [m for m in L if len(m[1]["content"]) + len(m[2]["content"]) <= MAX_CAR]
    random.Random(1447).shuffle(L)
    return L[:N]


def demander(msgs):
    corps = json.dumps({"model": MODELE, "messages": msgs, "stream": False, "think": True, "keep_alive": "30m",
                        "options": {"num_ctx": 12288, "num_predict": 4096}}).encode()
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat", corps, {"Content-Type": "application/json"})
    d = json.load(urllib.request.urlopen(req, timeout=1200))["message"]
    pensee = (d.get("thinking") or "").strip()
    return (f"<think>\n{pensee}\n</think>\n\n" if pensee else "") + d["content"].strip()


def generer():
    sortie = D / "eleve.jsonl"
    fait = {json.loads(l)["i"] for l in open(sortie)} if sortie.exists() else set()
    verrou = Lock()
    f = open(sortie, "a")

    def un(item):
        i, m = item
        try:
            rep = demander(m[:2])
        except Exception as e:
            print(i, "ERREUR", e, flush=True)
            return
        mauv, hors = fautes(rep, m[1]["content"])
        with verrou:
            f.write(json.dumps({"i": i, "messages": m, "eleve": rep, "mauvaises": mauv, "hors": hors},
                               ensure_ascii=False) + "\n")
            f.flush()
        print(i, "fautes", len(mauv), "hors", len(hors), flush=True)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(un, [(i, m) for i, m in enumerate(exemples()) if i not in fait]))


def paires():
    R = [json.loads(l) for l in open(D / "eleve.jsonl")]
    out = []
    for r in R:
        m = r["messages"]
        prof_mauv, prof_hors = fautes(m[2]["content"], m[1]["content"])
        if (r["mauvaises"] or r["hors"]) and not prof_mauv and not prof_hors:
            out.append({"prompt": m[:2],
                        "chosen": [{"role": "assistant", "content": m[2]["content"]}],
                        "rejected": [{"role": "assistant", "content": r["eleve"]}]})
    with open(D / "paires.jsonl", "w") as f:
        for p in out:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    print(f"{len(R)} réponses de l'élève, {len(out)} paires DPO")


if __name__ == "__main__":
    paires() if sys.argv[1:2] == ["paires"] else generer()
