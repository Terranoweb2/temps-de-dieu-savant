"""Test « comme un utilisateur » du MODE SAVANT (celui de la page par défaut) sur le site en service.

Pour chaque question : temps de réponse, et contrôle indépendant de ce qui est AFFICHÉ :
 S1  chaque citation « … » (≥ 15 caractères) suivie de [n] se retrouve mot pour mot dans la source n
 S2  chaque renvoi [n] désigne une source fournie
 S3  hadith inventé (mawdu') cité alors que la question ne porte pas sur l'authenticité
 S4  clôture « Et Allah sait mieux. »
 S5  question de fiqh : pas de verdict (« c'est permis / interdit… ») hors citation
Usage : python test_savant.py [fichier_questions.txt]   → data/test_savant.json
"""
import json, re, sys, time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import audit  # norm, VERDICT, FIQH, AUTHENTICITE (code de contrôle indépendant de citations.py)

URL = "http://127.0.0.1:8200/api/question"
ROOT = Path.home() / "TempsDeDieu"

QUESTIONS = [
    "Salam alaykum",
    "Qui es-tu et qui t'a conçu ?",
    "Quelle est la récompense de celui qui jeûne le Ramadan ?",
    "Que dit le verset du Trône et quel est son sens ?",
    "Qui était Khadija, la première épouse du Prophète ?",
    "Raconte-moi la bataille de Badr.",
    "Le hadith « Cherchez la science même jusqu'en Chine » est-il authentique ?",
    "Est-ce que je peux faire la prière assis si j'ai mal au dos ?",
    "Quel âge avait Aïcha lors de son mariage avec le Prophète ?",
    "Que dit l'islam sur la colère ?",
    "Comment le Prophète traitait-il les orphelins ?",
    "Que disent le Coran et la Bible sur la naissance de Jésus ?",
    "Quelles sont les conditions de validité de la prière ?",
    "Que dit le Coran sur l'usure (riba) ?",
    "Quel est le meilleur club de football ?",
]


def poser(q):
    texte, sources, t0, premier = "", [], time.time(), None
    with requests.post(URL, json={"question": q, "historique": [], "strict": False, "mode": "savant"},
                       stream=True, timeout=900) as r:
        for l in r.iter_lines():
            if not l:
                continue
            o = json.loads(l)
            if "sources" in o:
                sources = o["sources"]
            if o.get("texte") and premier is None:
                premier = time.time() - t0
            texte += o.get("texte", "")
            if "erreur" in o:
                texte += "ERREUR " + o["erreur"]
    return texte, sources, time.time() - t0, premier


def controler(q, texte, sources):
    fautes, par_n = [], {s["n"]: s for s in sources}
    corps = texte.split("\n\nSources citées")[0]
    nb_cit = 0
    for m in re.finditer(r"«([^»]{15,})»\s*\[(\d+)\]", corps):
        nb_cit += 1
        c, n = m.group(1), int(m.group(2))
        s = par_n.get(n)
        if not s:
            fautes.append(f"S2 renvoi [{n}] inexistant")
            continue
        champs = " ".join(audit.norm(s.get(k, "")) for k in ("texte_fr", "texte_ar", "tafsir_fr", "explication_fr"))
        morceaux = [audit.norm(x) for x in re.split(r"\[…\]|\[\.\.\.\]|…|\.\.\.", c)]
        if not all(x in champs for x in morceaux if len(x) >= 4):
            fautes.append(f"S1 citation non exacte dans [{n}] : {c[:70]!r}")
        if s.get("classe") == "mawdu" and not audit.AUTHENTICITE.search(q):
            fautes.append(f"S3 hadith inventé cité [{n}]")
    for n in map(int, re.findall(r"\[(\d+)\]", corps)):
        if n not in par_n:
            fautes.append(f"S2 renvoi [{n}] inexistant")
    if not texte.rstrip().endswith("Et Allah sait mieux.") and sources:
        fautes.append("S4 clôture absente")
    if audit.FIQH.search(q):
        prose = re.sub(r"«[^»]*»", "", corps)
        if audit.VERDICT.search(prose):
            fautes.append(f"S5 verdict hors citation : {audit.VERDICT.search(prose).group(0)!r}")
    return sorted(set(fautes)), nb_cit


def main():
    qs = [l.strip() for l in open(sys.argv[1], encoding="utf-8") if l.strip()] if len(sys.argv) > 1 else QUESTIONS
    rapport = []
    for i, q in enumerate(qs, 1):
        texte, sources, duree, premier = poser(q)
        fautes, nb = controler(q, texte, sources)
        rapport.append({"question": q, "duree_s": round(duree, 1), "premier_mot_s": round(premier or 0, 1),
                        "citations": nb, "fautes": fautes, "reponse": texte})
        print(f"{i}/{len(qs)} {'OK' if not fautes else 'KO'} {duree:5.0f} s  {nb} cit. | {q}", flush=True)
        for f in fautes:
            print("      ", f, flush=True)
    json.dump(rapport, open(ROOT / "data/test_savant.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ok = sum(1 for r in rapport if not r["fautes"])
    print(f"\nRÉSULTAT mode savant : {ok}/{len(rapport)} sans faute, {sum(r['citations'] for r in rapport)} citations, "
          f"durée médiane {sorted(r['duree_s'] for r in rapport)[len(rapport)//2]} s")


if __name__ == "__main__":
    main()
