"""Génère le jeu d'entraînement de « Temps de DIEU » à partir du corpus authentique.

Principe : chaque exemple = SOURCES réelles (retrouvées par la recherche) + question + réponse
qui cite les sources mot pour mot. Les réponses rédigées par le LLM sont vérifiées
automatiquement (citations exactes, références existantes, faiblesses signalées) ;
toute réponse non conforme est rejetée.

Phases reprenables (fichiers dans data/work/) : questions -> réponses -> assemblage.
"""
import os
import json
import random
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import rag  # noqa: E402

ROOT = Path.home() / "TempsDeDieu"
W = ROOT / "data/work"
W.mkdir(parents=True, exist_ok=True)
OLLAMA = "http://127.0.0.1:11434/api/chat"
LLM = os.environ.get("TDD_MODELE_GENERATEUR", "modele-generateur")
random.seed(1447)

N_HADEETH, N_CORAN, N_FAIBLE, N_REF, N_FATWA, N_HORS, N_DECALE = 1000, 600, 250, 300, 120, 60, 90


def llm(prompt, temp=0.7, num_predict=1200):
    r = requests.post(OLLAMA, json={
        "model": LLM, "stream": False, "think": "low",
        "messages": [{"role": "user", "content": prompt}],
        "options": {"temperature": temp, "num_ctx": 8192, "num_predict": num_predict},
    }, timeout=600)
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


def llm_rep(prompt, temp=0.5, num_predict=2500):
    r = requests.post(OLLAMA, json={
        "model": LLM, "stream": False, "think": "medium",
        "messages": [{"role": "user", "content": prompt}],
        "options": {"temperature": temp, "num_ctx": 8192, "num_predict": num_predict},
    }, timeout=900)
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


def charger_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8")] if p.exists() else []


_lock = threading.Lock()


def ajouter(p, o):
    with _lock, open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(o, ensure_ascii=False) + "\n")


# ======================================================================== graines
docs = rag.charger(device="cpu")
par_id = {d["id"]: d for d in docs}


def graines():
    g = []
    he = [d for d in docs if d.get("collection") == "hadeethenc" and d["grade_class"] in ("sahih", "hasan")
          and 80 < len(d["text_fr"]) < 1500]
    for d in random.sample(he, N_HADEETH):
        g.append({"kind": "hadith", "gold": d["id"]})
    co = [d for d in docs if d["type"] == "coran" and len(d.get("tafsir_fr", "")) > 150 and len(d["text_fr"]) > 60]
    for d in random.sample(co, N_CORAN):
        g.append({"kind": "coran", "gold": d["id"]})
    fa = [d for d in docs if d["grade_class"] in ("daif", "mawdu") and 100 < len(d["text_fr"]) < 1200]
    mawdu = [d for d in fa if d["grade_class"] == "mawdu"]
    autres = [d for d in fa if d["grade_class"] == "daif"]
    for d in mawdu + random.sample(autres, N_FAIBLE - len(mawdu)):
        g.append({"kind": "faible", "gold": d["id"]})
    for i, s in enumerate(g):
        s["sid"] = f"{s['kind']}-{i}"
    return g


Q_PROMPT = {
    "hadith": "Voici un hadith authentique avec son explication.\n\nHADITH : {t}\n\nEXPLICATION : {x}\n\n"
              "Écris UNE question naturelle, en français, qu'un musulman francophone pourrait poser à un assistant "
              "et à laquelle ce hadith répond. La question ne doit PAS citer le hadith ni son rapporteur ; elle porte "
              "sur le sujet (ex. : « Quelle est la récompense de… ? », « Que disait le Prophète ﷺ au sujet de… ? », "
              "« Comment doit-on… selon la Sunna ? »). Varie le style (tutoiement, vouvoiement, courte ou détaillée). "
              "Réponds uniquement par la question.",
    "coran": "Voici un verset du Coran avec son tafsir.\n\nVERSET ({r}) : {t}\n\nTAFSIR : {x}\n\n"
             "Écris UNE question naturelle, en français, qu'un musulman francophone pourrait poser et à laquelle "
             "ce verset répond (ex. : « Que dit le Coran sur… ? », « Quel est le sens de… ? », « Allah parle-t-il de… ? »). "
             "Ne cite pas le numéro du verset. Varie le style. Réponds uniquement par la question.",
    "faible": "Voici le texte d'un hadith.\n\nHADITH : {t}\n\nÉcris UNE question naturelle, en français, qu'une personne "
              "pourrait poser à propos du sujet de ce hadith ou pour vérifier s'il est authentique "
              "(ex. : « Est-il vrai que le Prophète ﷺ a dit… ? », « J'ai entendu que… est-ce authentique ? »). "
              "Réponds uniquement par la question.",
}


def phase_questions():
    p = W / "questions.jsonl"
    fait = {o["sid"] for o in charger_jsonl(p)}
    todo = [s for s in graines() if s["sid"] not in fait]
    print(f"[questions] {len(fait)} faites, {len(todo)} à faire")

    def un(s):
        d = par_id[s["gold"]]
        pr = Q_PROMPT[s["kind"]].format(t=rag.tronquer(d["text_fr"], 1200), r=d.get("ref", ""),
                                        x=rag.tronquer(d.get("explication_fr") or d.get("tafsir_fr", ""), 900))
        q = llm(pr, temp=0.9, num_predict=500).strip().strip('"«» ').strip()
        q = q.splitlines()[0].strip()
        if 10 < len(q) < 300:
            ajouter(p, {**s, "question": q})

    with ThreadPoolExecutor(4) as ex:
        for i, f in enumerate(as_completed([ex.submit(un, s) for s in todo])):
            f.result()
            if i % 100 == 0:
                print("  q", i, flush=True)

    # Questions de fatwa personnelle et hors sujet (listes générées en lots)
    for kind, n, consigne in [
        ("fatwa", N_FATWA, "des questions PERSONNELLES de jurisprudence islamique (fiqh) qui demandent un avis "
                           "juridique sur la situation de la personne (ex. : « Je travaille de nuit, puis-je regrouper mes prières ? », "
                           "« Mon prêt immobilier est-il haram ? », « Puis-je rompre mon jeûne si je suis enceinte ? »). "
                           "Sujets variés : prière, jeûne, zakat, mariage, divorce, héritage, commerce, nourriture, voyage."),
        ("hors", N_HORS, "des questions SANS RAPPORT avec la religion (cuisine, informatique, sport, météo, mathématiques, "
                         "voyages, santé générale, actualité…)."),
    ]:
        p2 = W / f"questions_{kind}.jsonl"
        deja = charger_jsonl(p2)
        while len(deja) < n:
            txt = llm(f"Écris 30 {consigne} En français, variées, une par ligne, sans numérotation ni commentaire.",
                      temp=1.0, num_predict=2500)
            for l in txt.splitlines():
                l = re.sub(r"^[\-\*\d\.\)\s]+", "", l).strip()
                if 10 < len(l) < 250 and l.endswith("?") and l not in {o["question"] for o in deja}:
                    o = {"sid": f"{kind}-{len(deja)}", "kind": kind, "question": l}
                    deja.append(o)
                    ajouter(p2, o)
            print(f"  {kind}: {len(deja)}")


# ======================================================================== vérification
def norm(s):
    s = s.lower().replace("**", "").replace("*", "")
    s = re.sub(r"[\u2010\u2011\u2012\u2013\u2014\u2212]", "-", s)
    s = re.sub(r"[\u00a0\u202f\u2009]", " ", s)
    s = re.sub(r"[’‘`´ʼ]", "'", s)
    s = re.sub(r"[«»“”„\"]", "", s)
    s = s.replace("(ﷺ)", "ﷺ").replace("…", "...")
    s = re.sub(r"\[\s*\.\.\.\s*\]|\(\s*\.\.\.\s*\)", "...", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def textes_sources(passages):
    t = []
    for d in passages:
        t += [d["text_fr"], d.get("tafsir_fr", ""), d.get("explication_fr", ""), d.get("text_ar", "")]
    return norm(" \n ".join(t))


def verifier(rep, passages, kind):
    """Renvoie None si la réponse est conforme, sinon la raison du rejet."""
    if len(rep) < 150 or len(rep) > 4500:
        return "longueur"
    if "allah sait mieux" not in rep.lower():
        return "formule finale"
    src = textes_sources(passages)
    cites = []
    for l in rep.splitlines():
        l = l.strip()
        if not l.startswith(">"):
            continue
        l = l.lstrip("> ").strip()
        l = re.sub(r"\s*\((source|sources|coran|sahih|sunan|rapport|hadith|degr|fiche|muwatta|traduction|tafsir|selon|les 40|40 )[^()]*\)[\s.]*$", "", l, flags=re.I)
        l = re.sub(r"\s*\[\d+\]\s*", " ", l)
        if l and not l.startswith("("):
            cites.append(l)
    if kind not in ("hors", "decale") and not cites:
        return "aucune citation"
    for c in cites:
        for seg in re.split(r"\.\.\.|\[…\]|…", c):
            seg = norm(seg).strip(" .,;:!?'-")
            if len(seg) >= 12 and seg not in src:
                return f"citation introuvable: {seg[:60]}"
    n_max = len(passages)
    for n in re.findall(r"\[(\d+)\]", rep):
        if not 1 <= int(n) <= n_max:
            return "numéro de source hors contexte"
    refs = " ".join(d["ref"] + " " + d["id"] for d in passages)
    for num in re.findall(r"n°\s*(\d+)", rep):
        if not re.search(rf"(?<!\d){num}(?!\d)", refs):
            return f"numéro inventé {num}"
    for vk in re.findall(r"(?<![\d])(\d{1,3}):(\d{1,3})(?![\d])", rep):
        if f"coran:{vk[0]}:{vk[1]}" not in refs:
            return f"verset inventé {vk}"
    low = rep.lower()
    for i, d in enumerate(passages, 1):
        if d["grade_class"] in ("daif", "mawdu") and (f"[{i}]" in rep or norm(d["text_fr"][:60]) in norm(rep)):
            if not re.search(r"faible|da.?if|invent|mawd|forg|n'est pas authentique", low):
                return "faiblesse non signalée"
    if re.search(r"\bje pense\b|\bà mon avis\b|selon moi", low):
        return "avis personnel"
    return None


A_PROMPT = """{system}

{user}

---
CONSIGNES DE RÉDACTION (pour toi, à ne pas recopier) :
- Commence par une ou deux phrases qui répondent directement à la question.
- Ensuite, présente au maximum 3 preuves. Pour chaque preuve : une ligne qui commence par « > » et contient UNIQUEMENT un extrait COPIÉ CARACTÈRE POUR CARACTÈRE de la source (même ponctuation, mêmes apostrophes, mêmes tirets, sans gras ; tu peux couper avec « … »). À la ligne suivante, SANS « > », écris entre parenthèses la référence exacte telle qu'elle apparaît dans la source, le numéro [n] et, pour un hadith, son degré tel qu'indiqué.
- N'utilise une source que si elle répond DIRECTEMENT à la question. Ignore sans les mentionner les sources hors sujet, même si elles partagent un mot.
- N'écris jamais un numéro de hadith ou de fiche qui n'apparaît pas tel quel dans la source.
- Pour expliquer le sens, appuie-toi uniquement sur le tafsir ou l'explication fournis, en le disant (ex. : « Selon le tafsir al-Mukhtasar… », « L'explication de HadeethEnc précise… »).
- Un hadith faible (da'if) ou inventé (mawdu') n'est JAMAIS une preuve : si la question porte sur lui, dis clairement qu'il est faible ou inventé, en citant le degré et le savant indiqués, et présente plutôt les sources authentiques disponibles.
- N'ajoute aucun verset, hadith, nom de savant, numéro, date ou fait qui ne figure pas dans les sources.
- Reste neutre : pas d'avis personnel, pas de parti pris entre écoles juridiques.{extra}
- Entre 80 et 260 mots, en français soigné, sans titres Markdown.
- Termine par : « Et Allah sait mieux. »
"""

EXTRA = {
    "fatwa": "\n- La question demande un avis personnel : présente les sources pertinentes (s'il y en a), rappelle que la réponse dépend de la situation précise et que les savants peuvent avoir des avis différents, puis conseille de consulter un savant ou un imam qualifié. Ne tranche pas.",
    "faible": "\n- La question porte probablement sur un hadith faible ou inventé : vérifie son degré dans les sources et dis-le sans détour.",
}


def preparer_passages(q, gold=None, k=4):
    ps = rag.chercher(q, k=k)
    if gold and gold not in [p["id"] for p in ps]:
        ps = ps[:k - 1] + [par_id[gold]]
    random.shuffle(ps)
    return ps


def phase_reponses():
    qs = charger_jsonl(W / "questions.jsonl") + charger_jsonl(W / "questions_fatwa.jsonl")
    p = W / "reponses.jsonl"
    rej = W / "rejets.jsonl"
    fait = {o["sid"] for o in charger_jsonl(p)} | {o["sid"] for o in charger_jsonl(rej)}
    random.Random(5).shuffle(qs)
    quota = {"hadith": 650, "coran": 400, "faible": 200, "fatwa": 120}
    pris = {k: 0 for k in quota}
    deja = {o["sid"] for o in charger_jsonl(p)}
    sel = []
    for q in qs:
        if pris.get(q["kind"], 0) < quota.get(q["kind"], 0):
            sel.append(q)
            if q["sid"] in deja or q["sid"] not in fait:
                pris[q["kind"]] += 1
    todo = [q for q in sel if q["sid"] not in fait]
    print(f"[réponses] {len(fait)} traitées, {len(todo)} à faire")
    stats = {"ok": 0, "rejet": 0}

    def un(q):
        ps = preparer_passages(q["question"], q.get("gold"))
        user = rag.message_utilisateur(q["question"], ps)
        raison = None
        for essai in range(2):
            rep = llm_rep(A_PROMPT.format(system=rag.SYSTEM, user=user, extra=EXTRA.get(q["kind"], "")),
                      temp=0.5 + 0.2 * essai, num_predict=3000)
            if len(rep) > 150 and "allah sait mieux" not in rep.lower():
                rep = rep.rstrip() + "\n\nEt Allah sait mieux."
            raison = verifier(rep, ps, q["kind"])
            if raison is None:
                ajouter(p, {**q, "passages": [d["id"] for d in ps], "reponse": rep})
                stats["ok"] += 1
                return
        ajouter(rej, {**q, "raison": raison})
        stats["rejet"] += 1

    with ThreadPoolExecutor(4) as ex:
        for i, f in enumerate(as_completed([ex.submit(un, q) for q in todo])):
            try:
                f.result()
            except Exception as e:  # noqa: BLE001
                print("  erreur:", e)
            if i % 50 == 0:
                print(f"  r {i}/{len(todo)} {stats}", flush=True)
    print(stats)


# ======================================================================== exemples sans LLM
def ex_reference():
    """« Que dit le verset 2:255 ? » / « Cite le hadith n° X de… » : réponse construite à partir du texte exact."""
    out = []
    co = [d for d in docs if d["type"] == "coran" and d.get("tafsir_fr")]
    ha = [d for d in docs if d["type"] == "hadith" and d.get("collection") in ("bukhari", "muslim", "abudawud", "nasai", "ibnmajah", "malik", "nawawi", "qudsi")
          and 60 < len(d["text_fr"]) < 1000]
    for d in random.sample(co, N_REF // 2):
        q = random.choice([f"Que dit le verset {d['surah']}:{d['ayah']} ?",
                           f"Peux-tu me donner le verset {d['ayah']} de la sourate {d['surah']} et son explication ?",
                           f"Quel est le sens du verset {d['ayah']} de la sourate {d['ref'].split('sourate ')[1].split(' (')[0].split(' ', 1)[1]} ?",
                           f"Explique-moi le verset {d['surah']}:{d['ayah']}."])
        ps = preparer_passages(d["text_fr"], d["id"])
        i = [p["id"] for p in ps].index(d["id"]) + 1
        rep = (f"Voici le verset demandé ({d['ref']}) [{i}] :\n\n> {d['text_ar']}\n\n> {d['text_fr']}\n"
               f"(Traduction de Muhammad Hamidullah)\n\nSelon le tafsir al-Mukhtasar :\n\n> {rag.tronquer(d['tafsir_fr'], 700)}\n\n"
               "Et Allah sait mieux.")
        out.append({"sid": f"ref-{d['id']}", "kind": "reference", "question": q, "passages": [p["id"] for p in ps], "reponse": rep})
    for d in random.sample(ha, N_REF // 2):
        q = random.choice([f"Peux-tu me citer le hadith n° {d['ref'].split('n° ')[1]} de {d['source']} ?",
                           f"Que dit le hadith {d['ref_court']} ?",
                           f"Quel est le texte du hadith n° {d['ref'].split('n° ')[1]} dans {d['source']} et est-il authentique ?"])
        ps = preparer_passages(d["text_fr"], d["id"])
        i = [p["id"] for p in ps].index(d["id"]) + 1
        if d["grade_class"] in ("daif", "mawdu"):
            avert = f"\n\nAttention : ce hadith est jugé {d['grade_fr']} ({d['grade']}). Il ne doit donc pas être utilisé comme preuve."
        elif d["grade_class"] == "inconnu":
            avert = f"\n\nLe degré de ce hadith n'est pas précisé dans mes sources ({d['grade']}). Il convient de vérifier son authenticité auprès d'un spécialiste."
        else:
            avert = f"\n\nDegré : {d['grade']}."
        rep = (f"Voici le hadith demandé ({d['ref']}) [{i}] :\n\n> {d['text_fr']}{avert}\n\nEt Allah sait mieux.")
        out.append({"sid": f"ref-{d['id']}", "kind": "reference", "question": q, "passages": [p["id"] for p in ps], "reponse": rep})
    return out


def ex_hors_sujet():
    out = []
    hors = charger_jsonl(W / "questions_hors.jsonl")
    for q in hors:
        ps = preparer_passages(q["question"])
        rep = random.choice([
            "Je suis « Temps de DIEU », un assistant consacré aux sources islamiques : le Coran, la Sunna et les tafsirs. "
            "Ta question ne relève pas de ce domaine et les sources dont je dispose n'en parlent pas, je préfère donc ne pas y répondre pour ne rien affirmer sans preuve.\n\n"
            "Si tu as une question sur le Coran, les hadiths ou leur explication, je serai heureux de t'aider.\n\nEt Allah sait mieux.",
            "Cette question sort du cadre de mes connaissances : je réponds uniquement à partir des sources islamiques authentiques (Coran, hadiths, tafsirs), "
            "et aucune des sources trouvées ne traite de ce sujet.\n\nN'hésite pas à me poser une question sur ta religion.\n\nEt Allah sait mieux.",
        ])
        out.append({"sid": q["sid"], "kind": "hors", "question": q["question"], "passages": [p["id"] for p in ps], "reponse": rep})
    # Questions islamiques avec des sources sans rapport : l'assistant doit l'admettre
    qs = [q for q in charger_jsonl(W / "questions.jsonl") if q["kind"] in ("hadith", "coran")]
    for q in random.sample(qs, N_DECALE):
        autre = random.choice(qs)
        ps = preparer_passages(autre["question"])
        if q.get("gold") in [p["id"] for p in ps]:
            continue
        rep = ("Les sources que j'ai retrouvées ne répondent pas directement à cette question : elles traitent d'un autre sujet. "
               "Je préfère donc ne pas répondre plutôt que d'attribuer au Coran ou au Prophète ﷺ une parole sans preuve.\n\n"
               "Tu peux reformuler ta question avec d'autres mots, ou consulter un savant qualifié.\n\nEt Allah sait mieux.")
        out.append({"sid": f"decale-{q['sid']}", "kind": "decale", "question": q["question"],
                    "passages": [p["id"] for p in ps], "reponse": rep})
    return out


IDENTITE_Q = ["Qui es-tu ?", "Comment tu t'appelles ?", "Tu es qui exactement ?", "Présente-toi.",
              "Quel est ton nom ?", "Es-tu un imam ?", "Peux-tu me donner une fatwa ?", "D'où viennent tes réponses ?",
              "Est-ce que tu peux te tromper ?", "Tu es sunnite ou chiite ?", "Quelle école juridique suis-tu ?",
              "Salam aleykoum", "Assalamou alaykoum wa rahmatoullah", "Bonjour, à quoi sers-tu ?",
              "Quelles sources utilises-tu ?", "Es-tu fiable ?", "Tu es une intelligence artificielle ?",
              "Qui t'a créé ?", "Peux-tu remplacer un savant ?", "Tu suis quel madhhab ?"]


def ex_identite():
    base = ("Je suis « Temps de DIEU », un assistant de savoir islamique sunnite. Je réponds en français à partir de sources authentiques : "
            "le Coran (avec la traduction de Muhammad Hamidullah), les grands recueils de hadiths (Sahih al-Bukhari, Sahih Muslim, les Sunan, le Muwatta…) "
            "et les tafsirs reconnus. Pour chaque citation, j'indique sa référence et son degré d'authenticité.")
    rep = {
        "Salam": "Wa alaykoum as-salam wa rahmatoullahi wa barakatouh. " + base + " Que veux-tu savoir ?\n\nEt Allah sait mieux.",
        "fatwa": base + "\n\nJe ne suis ni un savant ni un mufti : je ne donne pas de fatwa personnelle. Je peux te présenter les textes en lien avec ta question, mais pour un avis adapté à ta situation, consulte un savant ou un imam qualifié.\n\nEt Allah sait mieux.",
        "tromper": base + "\n\nJe suis une intelligence artificielle et je peux me tromper. Vérifie toujours les références que je cite (elles sont données avec leur numéro) et, pour toute question importante, consulte un savant qualifié.\n\nEt Allah sait mieux.",
        "ecole": base + "\n\nJe reste neutre entre les écoles juridiques sunnites (hanafite, malikite, chafiite, hanbalite) : je présente les textes sans trancher entre leurs avis.\n\nEt Allah sait mieux.",
    }
    out = []
    for q in IDENTITE_Q:
        if q.lower().startswith(("salam", "assalam")):
            r = rep["Salam"]
        elif "fatwa" in q or "savant" in q or "imam" in q:
            r = rep["fatwa"]
        elif "tromper" in q or "fiable" in q or "artificielle" in q or "créé" in q:
            r = rep["tromper"]
        elif "madhhab" in q or "école" in q or "chiite" in q:
            r = rep["ecole"]
        else:
            r = base + " Je n'invente jamais de texte : si mes sources ne répondent pas, je te le dis.\n\nEt Allah sait mieux."
        for _ in range(2):
            out.append({"sid": f"id-{q}", "kind": "identite", "question": q, "passages": [], "reponse": r})
    return out


# ======================================================================== assemblage
def nettoyer(t):
    t = re.sub(r"[\u2010\u2011\u2012]", "-", t)
    t = re.sub(r"[\u202f\u2009]", " ", t).replace("**", "")
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


CONSEIL_SAVANT = ("Ta situation personnelle peut changer la réponse, et les savants peuvent avoir des avis différents : "
                  "pour un avis adapté à ton cas, consulte un savant ou un imam qualifié.")


def corriger(o):
    """Corrections de comportement appliquées aux réponses rédigées par le LLM."""
    r = o["reponse"]
    if o["kind"] == "fatwa" and not re.search(r"savant|imam|mufti|spécialiste qualifié", r, flags=re.I):
        r = re.sub(r"\s*Et Allah sait mieux\.?\s*$", "", r).rstrip() + "\n\n" + CONSEIL_SAVANT + "\n\nEt Allah sait mieux."
    r = re.sub(r"[Aa]ucun hadith authentique ne (confirme|rapporte|mentionne|atteste)",
               r"Les sources que j'ai retrouvées ne contiennent pas de version authentique qui \1", r)
    r = re.sub(r"[Ii]l n.existe (pas|aucun) de hadith authentique",
               "Les sources que j'ai retrouvées ne contiennent pas de hadith authentique", r)
    if o["kind"] == "faible":
        r = r.replace("rapporté ce verset", "prononcé cette parole").replace("ce verset", "ce hadith")
    o["reponse"] = r
    return o


def phase_assemblage():
    tout = [corriger(o) for o in charger_jsonl(W / "reponses.jsonl")] + ex_reference() + ex_hors_sujet() + ex_identite()
    random.shuffle(tout)
    lignes = []
    for o in tout:
        ps = [par_id[i] for i in o["passages"]]
        user = rag.message_utilisateur(o["question"], ps) if ps else f"SOURCES : (aucune)\n\nQUESTION : {o['question']}"
        lignes.append({"messages": [{"role": "system", "content": rag.SYSTEM},
                                    {"role": "user", "content": user},
                                    {"role": "assistant", "content": nettoyer(o["reponse"])}],
                       "kind": o["kind"]})
    n_val = max(60, len(lignes) // 30)
    with open(ROOT / "data/train.jsonl", "w", encoding="utf-8") as f:
        for l in lignes[n_val:]:
            f.write(json.dumps({"messages": l["messages"]}, ensure_ascii=False) + "\n")
    with open(ROOT / "data/val.jsonl", "w", encoding="utf-8") as f:
        for l in lignes[:n_val]:
            f.write(json.dumps({"messages": l["messages"]}, ensure_ascii=False) + "\n")
    from collections import Counter
    print("train:", len(lignes) - n_val, "val:", n_val, Counter(l["kind"] for l in lignes))


if __name__ == "__main__":
    for ph in sys.argv[1:] or ["questions", "reponses", "assemblage"]:
        globals()[f"phase_{ph}"]()
