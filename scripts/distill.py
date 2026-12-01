"""Étape 2 (distillation) : données d'entraînement d'un modèle moyen qui imite le mode savant (35B).

  python distill.py questions            # banque de questions variées (le 35B les rédige, par thème)
  python distill.py generer [--max N]    # chaque question passe par le VRAI service en mode savant (≈ 1 min 30 chacune)
  python distill.py filtrer              # ne garde que les réponses que l'application n'a pas eu à corriger
                                         # → data/distill/train.jsonl et val.jsonl (format conversation, pour Soup)

Les réponses retenues ont passé tout le contrôle (citations mot pour mot, renvois, numéros) SANS correction :
le modèle élève apprend donc des réponses où chaque citation était déjà exacte. Les sujets sensibles sont listés
à part (a_relire.jsonl) pour une relecture humaine avant l'entraînement.
"""
import json
import os
import random
import re
import sys
import time
from pathlib import Path

import requests

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
ROOT = ICI.parent
D = ROOT / "data/distill"
D.mkdir(parents=True, exist_ok=True)
OLLAMA = "http://127.0.0.1:11434"
SERVICE = os.environ.get("TDD_SERVICE", "http://127.0.0.1:8200/api/question")
MODELE = os.environ.get("TDD_MODELE_ENSEIGNANT", "modele-enseignant")

THEMES = [
    # croyance
    "l'unicité d'Allah (tawhîd) et Ses noms", "les anges", "les prophètes avant Muhammad (Adam, Noé, Abraham, Moïse, Jésus…)",
    "le Jour dernier, la tombe, le paradis et l'enfer", "le destin (qadar)", "les djinns et la sorcellerie", "la foi et ses branches",
    # Coran
    "le sens de versets précis (avec numéro sourate:verset)", "les sourates courtes et leur mérite", "l'histoire de la compilation du Coran",
    "le tafsir d'Ibn Kathîr sur des versets connus", "les récits coraniques (Yûsuf, gens de la caverne, Dhû l-Qarnayn…)",
    # sîra
    "la vie du Prophète à La Mecque", "l'Hégire et les débuts de Médine", "les batailles (Badr, Uhud, le Fossé, Hunayn, Tabûk)",
    "le traité d'al-Hudaybiya et la prise de La Mecque", "les épouses du Prophète", "la mort du Prophète et la succession",
    "les compagnons célèbres (Abû Bakr, ʿUmar, ʿUthmân, ʿAlî, Khâlid, Bilâl…)", "les femmes compagnes (Khadîja, Fâtima, Asmâʾ, Umm Salama…)",
    # sujets sensibles (franchise demandée)
    "les épisodes violents de la sîra (Qurayza, Kaʿb ibn al-Ashraf, ʿUrayna, poètes tués)", "l'âge d'ʿÂʾisha et les mariages du Prophète",
    "l'esclavage et les captives", "l'apostasie et le blasphème", "le statut de la femme (4:34, héritage, témoignage, voile)",
    "le jihad et les versets de combat (9:5, 9:29)", "les châtiments (lapidation, main coupée, flagellation)",
    "les versets sataniques et les récits contestés", "les juifs et les chrétiens dans le Coran et la sîra",
    "les hadiths qui choquent les lecteurs modernes (crachat, urine de chamelle, mouche dans la boisson…)",
    # pratique (sans fatwa personnelle)
    "la prière et les ablutions", "le jeûne du Ramadan", "la zakat et l'aumône", "le pèlerinage", "le mariage et le divorce",
    "la nourriture licite et l'alcool", "l'argent, l'intérêt et le commerce", "la musique, les images et les loisirs",
    # éthique
    "les parents et la famille", "le comportement, la colère, la patience, la sincérité", "les voisins, les pauvres, les orphelins",
    "le repentir et la miséricorde d'Allah", "les invocations et le dhikr",
    # science du hadith
    "l'authenticité des hadiths (sahih, faible, inventé)", "les hadiths célèbres mais faibles ou inventés", "al-Bukhârî, Muslim et les recueils",
    # divers
    "les divergences entre sunnites et chiites (exposé neutre)", "l'histoire des premiers califes et de la grande discorde",
    "les questions de non-musulmans curieux ou critiques sur l'islam", "les questions de convertis débutants",
    # raisonnement et critique comparative (demande de l'utilisateur, 2026-11-30)
    "comparer les versions d'un même événement selon le Coran, les hadiths, la sîra et at-Tabarî (divergences, laquelle est la mieux attestée)",
    "la critique historique académique des sources islamiques (datation de la sîra, origine des hadiths) et les réponses des savants du hadith",
    "l'histoire du texte coranique : compilation, manuscrits anciens, variantes de lecture (qirâʾât), critiques et réponses",
    "les récits communs au Coran et à la Bible (Adam, Noé, Abraham, Joseph, Moïse, Marie, Jésus) : ressemblances et différences",
    "comparer l'islam, le judaïsme et le christianisme (Dieu, prophétie, salut, loi, Jésus)",
    "les objections des critiques modernes (morale, science, violence, femmes) examinées preuve par preuve",
    "comparer les écoles et courants de l'islam (hanafites, malikites, chafiites, hanbalites, ashʿarites, athari, muʿtazilites, chiites, ibadites) sur un point précis",
    "évaluer la solidité d'un récit ou d'un hadith célèbre (chaîne, sources, témoignages indépendants, contradictions)",
    "les questions de raisonnement exigeantes (paradoxes théologiques, libre arbitre et destin, problème du mal, abrogation)",
]
STYLES = ("simple et direct", "familier, avec des fautes d'orthographe", "critique ou sceptique", "de suivi court (« et pourquoi ? »)",
          "précise, avec un numéro de hadith ou de verset", "d'un débutant qui ne connaît rien", "d'un étudiant avancé")


def ollama(systeme, texte, n=900):
    r = requests.post(f"{OLLAMA}/api/chat", json={
        "model": MODELE, "think": False, "stream": False, "keep_alive": "30m",
        "options": {"temperature": 0.9, "num_predict": n, "num_ctx": 24576},
        "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": texte}]}, timeout=300)
    return r.json()["message"]["content"]


def questions(par_theme=40):
    f = D / "questions.jsonl"
    faites = {json.loads(l)["theme"] for l in open(f)} if f.exists() else set()
    reelles = {json.loads(l)["question"].strip() for l in open(ROOT / "data/audit.jsonl")}
    with open(f, "a", encoding="utf-8") as out:
        if not faites:
            for q in sorted(reelles):
                out.write(json.dumps({"theme": "réelles", "question": q}, ensure_ascii=False) + "\n")
        for th in THEMES:
            if th in faites:
                continue
            vus = set()
            for style in STYLES:
                t = ollama("Tu rédiges des questions que de vrais utilisateurs francophones poseraient à un savant musulman en ligne. "
                           "Une question par ligne, sans numéro ni commentaire.",
                           f"Thème : {th}. Style : {style}. Écris {par_theme // len(STYLES) + 1} questions différentes et concrètes.")
                for l in t.split("\n"):
                    q = re.sub(r"^[\s\-•*\d.)]+", "", l).strip()
                    if 8 < len(q) < 300 and q.lower() not in vus:
                        vus.add(q.lower())
                        out.write(json.dumps({"theme": th, "style": style, "question": q}, ensure_ascii=False) + "\n")
            print(th, len(vus), flush=True)


def cles_audit(question):
    """Le service retire la salutation (« salam, … ») avant de journaliser : on cherche aussi la question sans elle."""
    sys.path.insert(0, str(ROOT / "app"))
    import conversation
    qs = {question}
    _, reste = conversation.repondre(question)
    if reste:
        qs.add(reste[1])
    return [f'"question": {json.dumps(x, ensure_ascii=False)}' for x in qs]


def une_reponse(q):
    for essai in range(60):  # service redémarré : on attend son retour (jusqu'à 10 min) au lieu de sauter la question
        t0 = time.time()
        try:
            with requests.post(SERVICE, json={"question": q["question"], "mode": "savant"}, stream=True, timeout=1500) as r:
                for _ in r.iter_lines():
                    pass
            break
        except requests.ConnectionError:
            time.sleep(10)
        except Exception as e:  # noqa: BLE001
            print("échec", q["question"][:60], e.__class__.__name__, flush=True)
            return None
    else:
        print("échec : service injoignable depuis 10 min", flush=True)
        return None
    # le service écrit sa trace (brut, final, corrections, sources) dans audit.jsonl : on reprend la dernière
    trace = None
    for l in open(ROOT / "data/audit.jsonl", encoding="utf-8"):
        if l.startswith('{"date"') and any(c in l for c in cles_audit(q["question"])):
            trace = l
    if not trace:
        return None
    o = json.loads(trace)
    return {**q, **{c: o.get(c, "") for c in ("brut", "final", "corrections", "sources", "pensee")}, "duree": round(time.time() - t0), "t": round(time.time())}


def generer(maxi=None, par=3):
    """par = nombre de questions envoyées en même temps (Ollama en accepte 4 : une place reste aux visiteurs)."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    qs = [json.loads(l) for l in open(D / "questions.jsonl")]
    f = D / "reponses.jsonl"
    faites = {json.loads(l)["question"] for l in open(f)} if f.exists() else set()
    a_faire = [q for q in qs if q["question"] not in faites]
    random.Random(1447).shuffle(a_faire)
    critique = set(THEMES[THEMES.index(next(t for t in THEMES if t.startswith("comparer les versions"))):])
    a_faire.sort(key=lambda q: q["theme"] not in critique)  # critique comparative d'abord (tri stable : reste mélangé)
    a_faire = a_faire[:maxi]
    t0, n = time.time(), 0
    with ThreadPoolExecutor(par) as ex:
        for fut in as_completed([ex.submit(une_reponse, q) for q in a_faire]):
            r = fut.result()
            if not r:
                continue
            n += 1
            with open(f, "a", encoding="utf-8") as out:
                out.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(f"{n}/{len(a_faire)} {r['duree']} s (débit {(time.time() - t0) / n:.0f} s/réponse) | {r['question'][:70]}",
                  flush=True)


GRAVES = re.compile(r"introuvable|paraphrase|non vérifié|inexistant|échec")  # vraies fautes : réponse écartée
SENSIBLE = re.compile(r"qurayza|ashraf|urayna|poète|a[iï]ch|zaynab|esclav|captiv|apostas|blasph|lapid|4:34|frapp|jihad|9:5|9:29|"
                      r"satanique|gharan|juif|chiite|safiyya|tu[ée]|ex[ée]cut|massacre", re.I)


def filtrer():
    import rag
    import savant
    par_id = {d["id"]: d for d in rag.charger()} | {d["id"]: d for d in rag.charger_histoire()} | {d["id"]: d for d in rag.charger_bible()}
    rs = [json.loads(l) for l in open(D / "reponses.jsonl")]
    garde, relire, ecart = [], [], 0
    for r in rs:
        # cible = la réponse APRÈS les petites corrections de l'application (citation ramenée au texte exact, renvoi
        # ajouté ou corrigé, traduction sans guillemets) ; la liste des sources, écrite par l'application, est retirée
        brut = r["final"].split("\n\nSources citées (textes vérifiés")[0]
        brut = re.sub(r" \(traduction libre de \[\d+\]\)", "", brut).strip() + "\n\nEt Allah sait mieux."
        for faux, juste in savant.RATES.items():  # corrections ajoutées après la génération (ex. Mahomet → Muhammad)
            brut = re.sub(faux, juste, brut)
        if any(GRAVES.search(c) for c in r["corrections"]) or not brut or r["final"].startswith("Le modèle ne répond pas"):
            ecart += 1
            continue
        ps = [par_id[i] for i in r["sources"] if i in par_id]
        ex = {"messages": [{"role": "system", "content": savant.SYSTEME},
                           {"role": "user", "content": f"{savant.contexte(ps, rag)}\n\nQUESTION : {rag._nombres_en_lettres(r['question'])}"},
                           {"role": "assistant", "content": (f"<think>\n{r['pensee'].strip()}\n</think>\n\n" if r.get("pensee") else "") + brut}]}
        (relire if SENSIBLE.search(r["question"]) else garde).append({**ex, "question": r["question"]})
    random.Random(1447).shuffle(garde)
    nval = max(1, len(garde) // 30)
    for nom, lot in (("train", garde[nval:]), ("val", garde[:nval]), ("a_relire", relire)):
        with open(D / f"{nom}.jsonl", "w", encoding="utf-8") as f:
            for ex in lot:
                f.write(json.dumps(ex if nom == "a_relire" else {"messages": ex["messages"]}, ensure_ascii=False) + "\n")
    print(f"{len(rs)} réponses : {len(garde) - nval} train, {nval} val, {len(relire)} sensibles à relire, {ecart} écartées (corrigées)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "questions":
        questions()
    elif cmd == "generer":
        generer(int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else None,
                int(sys.argv[sys.argv.index("--par") + 1]) if "--par" in sys.argv else 3)
    elif cmd == "filtrer":
        filtrer()
    else:
        print(__doc__)
