"""Serveur web de « Temps de DIEU » : recherche dans les sources authentiques + réponse du modèle.

Lancement : ~/Soup/.venv/bin/python ~/TempsDeDieu/app/server.py   (http://127.0.0.1:8200)
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

import requests
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import citations  # noqa: E402
import comptes  # noqa: E402
import conversation  # noqa: E402
import rag  # noqa: E402
import savant  # noqa: E402

OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MODELE = os.environ.get("TDD_MODELE", "temps-de-dieu")
PENSER = os.environ.get("TDD_PENSER", "1") == "1"   # réflexion avant réponse : plus lent (~1 min) mais bien plus exact
MODELE_SAVANT = os.environ.get("TDD_MODELE_SAVANT", "temps-de-dieu-savant")
ICI = Path(__file__).resolve().parent
VOIX_URL = os.environ.get("TDD_VOIX_URL", "http://127.0.0.1:7861")
CATALOGUE = Path(os.environ.get("TDD_CATALOGUE_VOIX", "voix/catalogue.json"))
AUDIO = ICI / "audio"
AUDIO.mkdir(exist_ok=True)

# Versets connus par leur nom (la recherche sémantique seule les retrouve mal)
ALIAS = {
    r"verset du tr[ôo]ne|ayat? ?al[- ]?kurs[iy]|ayatoul? ?kours?i": ["coran:2:255"],
    r"fatiha|f[aâ]tiha|sourate d'ouverture|al[- ]hamd": ["coran:1:1", "coran:1:2", "coran:1:5", "coran:1:6"],
    r"sourate al[- ]?ikhl[aâ]s|qoul houwa|qul huwa": ["coran:112:1", "coran:112:2", "coran:112:3", "coran:112:4"],
    r"derniers versets de (la )?(sourate )?al[- ]?baqara": ["coran:2:285", "coran:2:286"],
    r"verset de la lumi[eè]re": ["coran:24:35"],
}

# Sujets sensibles bien connus : textes de référence AUTHENTIQUES toujours montrés, mot pour mot,
# que le modèle les cite ou non (un petit modèle a tendance à éviter les textes qui dérangent).
# On montre les textes, on ne les commente pas : ni apologie, ni polémique.
SUJETS = {
    r"(a[iï]ch|aish).{0,60}(\b(â|a)ge\b|\bans\b|mari|[ée]pous|consomm)|(\b(â|a)ge\b|mari|[ée]pous|consomm).{0,60}(a[iï]ch|aish)":
        ["hadith:bukhari:5134", "hadith:bukhari:5158", "hadith:muslim:3480"],
    r"zayn[ae]b bint ja|zayn[ae]b.{0,50}(\bza[iy]d\b|[ée]pous|mari)|\bza[iy]d\b.{0,60}(zayn|adopt|fils|femme|divorc|[ée]pous)|"
    r"fils adoptif|adoptifs?\b|adopt[ée]":
        ["coran:33:37", "coran:33:40", "hadith:bukhari:4782", "hadith:bukhari:7420"],
    r"(frapp|battre|bat |corrig|violence).{0,40}(femme|[ée]pouse)|(femme|[ée]pouse).{0,40}(frapp|battre|violence)|\b4[:.]34\b":
        ["coran:4:34", "hadith:bukhari:5204", "hadith:muslim:6050"],
    r"apostat|apostasie|ridda|(changer?|quitter?|renier?|abandonner?) (de |sa |la |l['’])?(religion|islam)":
        ["hadith:nasai:4059", "hadith:bukhari:6922", "coran:2:217", "coran:2:256"],
    r"polygam|quatre (femmes|[ée]pouses)|plusieurs (femmes|[ée]pouses)":
        ["coran:4:3", "coran:4:129"],
    r"t[ée]moignage.{0,40}femme|femme.{0,40}t[ée]moign|deux femmes":
        ["coran:2:282", "hadith:bukhari:2658"],
    r"h[ée]ritage|h[ée]rit|part (de la|des) fille":
        ["coran:4:11"],
    r"ensorcel|sorcell|magie.{0,40}proph|proph.{0,40}magie":
        ["hadith:bukhari:5763"],
    r"qura[iy]za|qurayzah":
        ["hadith:bukhari:4028", "hadith:bukhari:3043"],
    r"verset de l['’][ée]p[ée]e|tuez les associateurs|\b9[:.]5\b|jizya|djizya|\b9[:.]29\b":
        ["coran:9:5", "coran:9:29"],
    r"lapid|rajm|fouet|adult[eè]re|fornicat":
        ["coran:24:2", "hadith:bukhari:2314"],
    r"main coup[ée]e|couper la main|voleu[rs]":
        ["coran:5:38"],
}

app = FastAPI(title="Temps de DIEU")
rag.charger(device=os.environ.get("TDD_DEVICE", "cuda"))
PAR_ID = {d["id"]: d for d in rag._docs}
PAR_HIST = {d["id"]: d for d in rag.charger_histoire()}


class Question(BaseModel):
    question: str
    historique: list = []
    strict: bool = True
    mode: str = ""   # "savant" (conversation naturelle, citations vérifiées) ou "strict" ; vide → selon strict


RECUEILS = [  # (motif dans la question, préfixe de référence du corpus)
    (r"bukh[aâ]r[iî]", "Sahih al-Bukhari"), (r"\bmuslim\b", "Sahih Muslim"),
    (r"ab[uoû]+\s*d[aâ]w[uoû]+d", "Sunan Abi Dawud"), (r"nas[aâ]['’]?[iî]", "Sunan an-Nasa'i"),
    (r"ibn\s*m[aâ]j[ae]h?", "Sunan Ibn Majah"), (r"muwatt?a|\bm[aâ]lik\b", "Muwatta de l'imam Malik"),
    (r"nawaw[iî]", "Les 40 hadiths de l'imam an-Nawawi"), (r"quds[iî]", "40 hadiths qudsi"),
]
PAR_REF = {d["ref"]: d for d in rag._docs}
MAX_NUM = {}
for _d in rag._docs:
    _m = re.match(r"^(.*?), hadith n° (\d+)", _d["ref"])
    if _m:
        MAX_NUM[_m.group(1)] = max(MAX_NUM.get(_m.group(1), 0), int(_m.group(2)))


def hadith_demande(q):
    """« hadith n° X de <recueil> » : renvoie (préfixe, numéro) si la question vise une fiche précise."""
    m = re.search(r"(?:n°|n[o°]\.?|num[ée]ro|hadith)\s*(\d{1,5})\b", q, flags=re.I)
    if not m:
        return None
    for motif, prefixe in RECUEILS:
        if re.search(motif, q, flags=re.I):
            return prefixe, int(m.group(1))
    return None


def passages_pour(q, k=6):
    forces = []
    dem = hadith_demande(q)
    if dem and f"{dem[0]}, hadith n° {dem[1]}" in PAR_REF:
        forces.append(PAR_REF[f"{dem[0]}, hadith n° {dem[1]}"])
    for motif, ids in ALIAS.items():
        if re.search(motif, q, flags=re.I):
            forces += [PAR_ID[i] for i in ids if i in PAR_ID]
    imposes = []
    for motif, ids in SUJETS.items():
        if re.search(motif, q, flags=re.I):
            imposes += [{**PAR_ID[i], "impose": True} for i in ids if i in PAR_ID]
    forces += imposes[:6]
    m = re.search(r"(?<!\d)(\d{1,3})\s*[:.]\s*(\d{1,3})(?!\d)", q)
    if m and f"coran:{m.group(1)}:{m.group(2)}" in PAR_ID:
        forces.append(PAR_ID[f"coran:{m.group(1)}:{m.group(2)}"])
    # « Prophète » seul ne suffit plus à exclure le Coran (ex. 33:37 sur le mariage avec Zaynab) : le reclasseur trie
    veut_hadith = re.search(r"\bhadiths?\b|sunna", q, flags=re.I)
    veut_coran = re.search(r"\bcoran|\bversets?\b|\bsourates?\b|tafsir", q, flags=re.I)
    # mérite / vertu / récompense d'une sourate : décrits dans les hadiths → pas de restriction au Coran
    merite = re.search(r"m[ée]rite|vertu|r[ée]compense|bienfait|faḍl|fadl|lire|r[ée]citer|r[ée]citation", q, flags=re.I)
    types = {"hadith"} if (veut_hadith and not veut_coran) else (
        {"coran"} if (veut_coran and not veut_hadith and not merite) else None)
    trouves = rag.chercher(q, k=k, types=types)
    vus, res = set(), []
    for d in forces + trouves:
        if d["id"] not in vus:
            vus.add(d["id"])
            res.append(d)
    return res[:max(k, len(forces) + 2)]


JOURNAL = Path(__file__).resolve().parent.parent / "data" / "audit.jsonl"


import threading
VERROU_JOURNAL = threading.Lock()  # plusieurs réponses en parallèle : une trace ne doit pas en couper une autre


def auditer(question, ps, brut, final, journal, pensee=""):
    """Trace de chaque réponse : texte brut du modèle, corrections appliquées, texte affiché."""
    import datetime
    try:
        with VERROU_JOURNAL, open(JOURNAL, "a", encoding="utf-8") as f:
            f.write(json.dumps({"date": datetime.datetime.now().isoformat(timespec="seconds"), "question": question,
                                "sources": [d["id"] for d in ps], "brut": brut, "final": final,
                                "corrections": journal, **({"pensee": pensee} if pensee else {})},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass


def vue_source(i, d):
    return {
        "n": i, "id": d["id"], "type": d["type"], "ref": d["ref"], "grade": d["grade"],
        "classe": d["grade_class"], "texte_fr": d["text_fr"], "texte_ar": d.get("text_ar", ""),
        "tafsir_fr": d.get("tafsir_fr", ""), "explication_fr": d.get("explication_fr", ""),
        "url": d.get("url", ""), "source": d.get("source", ""),
    }


# ---------- Comptes : 5 questions sans compte, puis inscription ----------

def ip_de(request):
    return (request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or (request.client.host if request.client else ""))


def est_local(request):
    """Outils lancés sur la machine (audit, tests) : sans quota. Les visiteurs passent par Cloudflare (en-tête CF)."""
    return (request.client and request.client.host in ("127.0.0.1", "::1")
            and not request.headers.get("cf-connecting-ip") and not request.headers.get("x-forwarded-for"))


def identite(request):
    return comptes.compte_de(request.cookies.get(comptes.COOKIE_SESSION)), request.cookies.get(comptes.COOKIE_ANONYME)


def refus_quota(request):
    """None si la question est permise (et comptée) ; sinon le motif ('compte_requis' ou 'plafond')."""
    if est_local(request):
        return None
    compte, visiteur = identite(request)
    return comptes.autoriser(compte, visiteur, ip_de(request))


MESSAGES_QUOTA = {
    "compte_requis": "Tu as utilisé tes 5 questions gratuites. Crée ton compte gratuit pour continuer à poser tes questions "
                     "à Temps de DIEU Savant, à l'écrit comme à voix haute.",
    "plafond": "Tu as atteint le nombre maximal de questions pour aujourd'hui. Reviens demain, in shâ' Allâh.",
}


def _cookie(rep, nom, valeur, jours):
    rep.set_cookie(nom, valeur, max_age=jours * 86400, httponly=True, secure=True, samesite="lax", path="/")


@app.get("/api/compte")
def compte_etat(request: Request):
    compte, visiteur = identite(request)
    nouveau = None
    if not visiteur:
        import secrets
        visiteur = nouveau = secrets.token_urlsafe(18)
    rep = JSONResponse(comptes.etat(compte, visiteur, ip_de(request)))
    if nouveau:
        _cookie(rep, comptes.COOKIE_ANONYME, nouveau, 400)
    return rep


class Inscription(BaseModel):
    nom: str = ""
    email: str
    mot_de_passe: str


@app.post("/api/compte/inscription")
def compte_inscription(i: Inscription, request: Request):
    try:
        cid = comptes.inscrire(i.nom, i.email, i.mot_de_passe)
    except comptes.ErreurCompte as e:
        raise HTTPException(400, str(e))
    rep = JSONResponse(comptes.etat(comptes.compte_de(jeton := comptes.ouvrir_session(cid)), None, ip_de(request)))
    _cookie(rep, comptes.COOKIE_SESSION, jeton, 90)
    return rep


@app.post("/api/compte/connexion")
def compte_connexion(i: Inscription, request: Request):
    try:
        cid = comptes.verifier(i.email, i.mot_de_passe, ip_de(request))
    except comptes.ErreurCompte as e:
        raise HTTPException(400, str(e))
    jeton = comptes.ouvrir_session(cid)
    rep = JSONResponse(comptes.etat(comptes.compte_de(jeton), None, ip_de(request)))
    _cookie(rep, comptes.COOKIE_SESSION, jeton, 90)
    return rep


@app.post("/api/compte/deconnexion")
def compte_deconnexion(request: Request):
    comptes.fermer_session(request.cookies.get(comptes.COOKIE_SESSION))
    rep = JSONResponse({"ok": True})
    rep.delete_cookie(comptes.COOKIE_SESSION, path="/")
    return rep


@app.post("/api/question")
def question(q: Question, request: Request):
    # conversation (salut, merci, ça va, qui es-tu…) : réponse naturelle de l'application, sans recherche ni modèle
    rep, reste = conversation.repondre(q.question, deja_parle=bool(q.historique))
    if rep:
        def bavarder():
            yield json.dumps({"sources": []}) + "\n"
            yield json.dumps({"texte": rep}) + "\n"
            auditer(q.question, [], "", rep, ["conversation (réponse sans recherche ni modèle)"])
        return StreamingResponse(bavarder(), media_type="application/x-ndjson")
    refus = refus_quota(request)
    if refus:
        def refuser():
            yield json.dumps({"sources": []}) + "\n"
            yield json.dumps({"quota": refus, "texte": MESSAGES_QUOTA[refus]}) + "\n"
        return StreamingResponse(refuser(), media_type="application/x-ndjson")
    prefixe = ""
    if reste:  # « Salam, que dit… » : on rend le salut, puis on traite la vraie question
        prefixe, q.question = reste

    def avec_salut(t):
        return f"{prefixe}\n\n{t}" if prefixe else t

    est_savant = q.mode == "savant" or (q.mode == "" and not q.strict)
    recherche = q.question
    if est_savant and q.historique and len(q.question.split()) < 7:  # « et pourquoi ? » : on cherche avec la question précédente
        prec = [h.get("content", "") for h in q.historique if h.get("role") == "user"]
        if prec:
            recherche = f"{prec[-1][:300]} {q.question}"
    ps = passages_pour(recherche, k=8 if est_savant else 6)
    systeme = rag.SYSTEM + ("\n\n" + citations.CONSIGNE_FIQH if citations.est_fiqh(q.question) else "")
    msgs = [{"role": "system", "content": systeme}]
    for h in q.historique[-4:]:
        if h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str):
            msgs.append({"role": h["role"], "content": h["content"][:2000]})
    msgs.append({"role": "user", "content": rag.message_utilisateur(q.question, ps)})

    dem = hadith_demande(q.question)
    if dem and f"{dem[0]}, hadith n° {dem[1]}" not in PAR_REF and dem[0] in MAX_NUM:
        msg = (f"Le hadith n° {dem[1]} n'existe pas dans {dem[0]} selon la numérotation utilisée ici "
               f"(de 1 à {MAX_NUM[dem[0]]}). Vérifie le numéro : les éditions n'ont pas toutes la même numérotation."
               "\n\nEt Allah sait mieux.")

        def introuvable():
            yield json.dumps({"sources": []}) + "\n"
            yield json.dumps({"texte": avec_salut(msg)}) + "\n"
            auditer(q.question, [], "", msg, ["numéro inexistant (réponse sans modèle)"])
        return StreamingResponse(introuvable(), media_type="application/x-ndjson")

    if est_savant:
        return StreamingResponse(repondre_savant(q, ps, avec_salut, recherche), media_type="application/x-ndjson")

    if not ps:  # aucun passage pertinent : réponse fixe, le modèle n'est pas sollicité
        msg = ("Je n'ai trouvé, dans le Coran, les hadiths et les tafsirs de ma base, aucun passage qui se rapporte "
               "à cette question. Je préfère ne rien affirmer sans source. Tu peux reformuler ta question "
               "(par exemple avec un mot-clé précis) ou la poser à un savant qualifié.\n\nEt Allah sait mieux.")

        def rien():
            yield json.dumps({"sources": []}) + "\n"
            yield json.dumps({"texte": avec_salut(msg)}) + "\n"
            auditer(q.question, [], "", msg, ["aucun passage pertinent (réponse sans modèle)"])
        return StreamingResponse(rien(), media_type="application/x-ndjson")

    def flux():
        yield json.dumps({"sources": [vue_source(i + 1, d) for i, d in enumerate(ps)]}) + "\n"
        try:
            with requests.post(f"{OLLAMA}/api/chat", json={
                "model": MODELE, "messages": msgs, "stream": True,
                "options": {"temperature": 0, "seed": 1447, "num_ctx": 8192, "repeat_penalty": 1.05, "num_predict": 1200},
            }, stream=True, timeout=600) as r:
                r.raise_for_status()
                brut = []
                for ligne in r.iter_lines():
                    if not ligne:
                        continue
                    o = json.loads(ligne)
                    brut.append(o.get("message", {}).get("content", ""))
                # réponse relue en entier avant affichage (citations, références, degrés, synthèse)
                final, journal = citations.controler_texte("".join(brut), ps, q.question, q.strict)
                yield json.dumps({"texte": avec_salut(final)}) + "\n"
                auditer(q.question, ps, "".join(brut), final, journal)
        except Exception as e:  # noqa: BLE001
            yield json.dumps({"erreur": f"Le modèle ne répond pas ({e.__class__.__name__}). Ollama est-il lancé ?"}) + "\n"

    return StreamingResponse(flux(), media_type="application/x-ndjson")


def sources_histoire(recherche, ps):
    """Ajoute aux hadiths/versets trouvés : sîra, histoire, tafsir d'Ibn Kathîr et fiches (+ les textes auxquels renvoient les fiches)."""
    q_ar = savant.question_arabe(recherche, OLLAMA, MODELE_SAVANT)
    hs = rag.chercher_histoire(recherche, k=4, question_ar=q_ar)
    try:
        bib = rag.chercher_bible(recherche)
    except Exception as e:  # noqa: BLE001
        print("bible : recherche impossible :", e.__class__.__name__, flush=True)
        bib = []
    vus = {d["id"] for d in ps}
    renvois = []
    for f in (d for d in hs if d["type"] == "fiche"):
        for rid in f.get("renvois", []):
            d = PAR_ID.get(rid) or PAR_HIST.get(rid)
            if d and rid not in vus:
                vus.add(rid)
                renvois.append(d)
    principaux = [d for d in renvois if d["type"] != "histoire"][:4]
    anciens = [d for d in renvois if d["type"] == "histoire"][:1]
    fiches = [d for d in hs if d["type"] == "fiche"]
    textes = [d for d in hs if d["type"] != "fiche" and d["id"] not in vus][:3]
    # au plus ~15 sources : au-delà, la réflexion du modèle s'allonge sans gain (textes imposés toujours gardés)
    base = [d for d in ps if d.get("impose")] + [d for d in ps if not d.get("impose")][:6 if fiches else 8]
    return base + principaux + fiches + textes + anciens + bib, q_ar


def repondre_savant(q, ps, avec_salut, recherche=None):
    """Mode savant : le grand modèle explique librement ; l'application vérifie les citations et écrit les références."""
    try:
        ps, q_ar = sources_histoire(recherche or q.question, ps)
    except Exception as e:  # noqa: BLE001  (la sîra est un complément : sans elle, on répond avec les hadiths)
        q_ar = f"échec recherche histoire : {e.__class__.__name__}"
    msgs = [{"role": "system", "content": savant.SYSTEME}]
    for h in q.historique[-6:]:
        if h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str):
            msgs.append({"role": h["role"], "content": h["content"][:3000]})
    msgs.append({"role": "user", "content": f"{savant.contexte(ps, rag)}\n\nQUESTION : {rag._nombres_en_lettres(q.question)}"})
    yield json.dumps({"sources": [vue_source(i + 1, d) for i, d in enumerate(ps)]}) + "\n"
    try:
        import time
        brut, pensee, dernier = [], [], time.time()
        with requests.post(f"{OLLAMA}/api/chat", json={
            "model": MODELE_SAVANT, "messages": msgs, "stream": True, "think": PENSER, "keep_alive": "30m",
            "options": {"temperature": 0.3, "seed": 1447, "num_ctx": 24576, "num_predict": 9000},
        }, stream=True, timeout=900) as r:
            r.raise_for_status()
            for ligne in r.iter_lines():
                if ligne:
                    m = json.loads(ligne).get("message", {})
                    brut.append(m.get("content", ""))
                    pensee.append(m.get("thinking", "") or "")  # réflexion gardée pour la distillation (étape 2)
                if time.time() - dernier > 15:  # ligne vide : garde la connexion ouverte pendant la réflexion
                    dernier = time.time()
                    yield "\n"
        brut = "".join(brut)
        relance = []
        if not brut.strip():  # réponse entièrement écrite dans la réflexion (jamais close) : on redemande sans réflexion
            relance = ["réflexion sans réponse visible : relance sans réflexion"]
            with requests.post(f"{OLLAMA}/api/chat", json={
                "model": MODELE_SAVANT, "messages": msgs, "stream": True, "think": False, "keep_alive": "30m",
                "options": {"temperature": 0.3, "seed": 1447, "num_ctx": 24576, "num_predict": 3000},
            }, stream=True, timeout=900) as r2:
                r2.raise_for_status()
                morceaux = []
                for ligne in r2.iter_lines():
                    if ligne:
                        morceaux.append(json.loads(ligne).get("message", {}).get("content", ""))
                    if time.time() - dernier > 15:
                        dernier = time.time()
                        yield "\n"
            brut = re.sub(r"<think>.*?(</think>|$)", "", "".join(morceaux), flags=re.S)
        if not brut.strip():
            brut = "Je n'ai pas réussi à formuler une réponse à cette question. Tu peux la reformuler avec d'autres mots."
            relance.append("échec de la relance : message d'excuse")
        final, journal = savant.controler(brut, ps)
        journal = relance + journal
        yield json.dumps({"texte": avec_salut(final)}) + "\n"
        auditer(q.question, ps, brut, final, ["mode savant", f"question arabe : {q_ar}"] + journal,
                pensee="".join(pensee))
    except Exception as e:  # noqa: BLE001
        yield json.dumps({"erreur": f"Le modèle ne répond pas ({e.__class__.__name__}). Ollama est-il lancé ?"}) + "\n"


# ---------- Conversation vocale : réponses courtes, parlées, diffusées phrase par phrase ----------

VOCAL_SYSTEME = (
    "Tu es « Temps de DIEU Savant », conçu par le Dr TOH Jean Georges Glacia avec VOIE TV, un savant sunnite bienveillant. "
    "Tu es en CONVERSATION VOCALE : tout ce que tu écris est lu à voix haute, comme dans un échange entre deux personnes.\n"
    "- Parle naturellement, avec des phrases courtes et simples, en tutoyant, avec chaleur. Ta première phrase est courte "
    "et répond directement.\n"
    "- Réponds en 3 à 6 phrases (moins de 110 mots), sauf si on te demande de développer.\n"
    "- Jamais de listes, de titres, de markdown, d'émojis, de parenthèses de références ni de numéros de pages.\n"
    "- Appuie-toi sur les SOURCES. Si tu cites un texte, cite UNE courte phrase mot pour mot entre « » suivie de son "
    "numéro [n], et dis d'où elle vient en mots simples (« Dans le Sahih d'al-Boukhari, le Prophète dit : … »). "
    "Signale si un hadith est faible.\n"
    "- Si les sources ne répondent pas, dis-le simplement, sans inventer.\n"
    "- Pas de fatwa personnelle : sur le licite et l'illicite, présente les textes et conseille un savant qualifié.\n"
    "- Termine souvent par une courte question pour poursuivre l'échange (« Tu veux que je te raconte la suite ? »).")
FIN_PHRASE = re.compile(r"(?<=[.!?…])[»\"']?\s+(?=[A-ZÀ-ÖØ-Þ«\"'(\-])")


def _phrase_controlee(phrase, ps, cites, journal):
    """Contrôle des citations d'une phrase (mêmes règles que le mode savant), sans la liste finale des sources."""
    t, j = savant.controler(phrase, ps)
    journal += j
    t = t.split("\n\nSources citées")[0].replace("\n\nEt Allah sait mieux.", "").strip()
    cites.update(int(n) for n in re.findall(r"\[(\d+)\]", t))
    return t


class Vocal(BaseModel):
    question: str
    historique: list = []


@app.post("/api/vocal")
def vocal(q: Vocal, request: Request):
    import time
    t0 = time.time()
    rep, reste = conversation.repondre(q.question, deja_parle=bool(q.historique))
    if rep:
        def bavarder():
            yield json.dumps({"phrase": rep}) + "\n"
            yield json.dumps({"fin": True, "sources": []}) + "\n"
            auditer(q.question, [], "", rep, ["vocal : conversation (sans modèle)"])
        return StreamingResponse(bavarder(), media_type="application/x-ndjson")
    refus = refus_quota(request)
    if refus:
        def refuser():
            yield json.dumps({"quota": refus, "phrase": MESSAGES_QUOTA[refus]}) + "\n"
            yield json.dumps({"fin": True, "sources": []}) + "\n"
        return StreamingResponse(refuser(), media_type="application/x-ndjson")
    prefixe = reste[0] if reste else ""
    question_txt = reste[1] if reste else q.question
    recherche = question_txt
    if q.historique and len(question_txt.split()) < 7:  # « et après ? » : on cherche avec la question précédente
        prec = [h.get("content", "") for h in q.historique if h.get("role") == "user"]
        if prec:
            recherche = f"{prec[-1][:300]} {question_txt}"

    def flux():
        if prefixe:
            yield json.dumps({"phrase": prefixe}) + "\n"
        ps = passages_pour(recherche, k=6)
        t_base = round(time.time() - t0, 1)
        try:
            ps, _ = sources_histoire(recherche, ps)
        except Exception:  # noqa: BLE001
            pass
        ps = ps[:10]
        t_rech = f"{t_base}+{round(time.time() - t0 - t_base, 1)}"
        msgs = [{"role": "system", "content": VOCAL_SYSTEME}]
        for h in q.historique[-6:]:
            if h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str):
                msgs.append({"role": h["role"], "content": h["content"][:1500]})
        msgs.append({"role": "user", "content": f"{savant.contexte(ps, rag)}\n\nQUESTION (à l'oral) : {question_txt}"})
        cites, journal, dites, tampon, brut = set(), [], [], "", []
        premiere = None
        try:
            with requests.post(f"{OLLAMA}/api/chat", json={
                "model": MODELE_SAVANT, "messages": msgs, "stream": True, "think": False, "keep_alive": "30m",
                "options": {"temperature": 0.4, "seed": 1447, "num_ctx": 24576, "num_predict": 500},
            }, stream=True, timeout=300) as r:
                r.raise_for_status()
                for ligne in r.iter_lines():
                    if not ligne:
                        continue
                    morceau = json.loads(ligne).get("message", {}).get("content", "")
                    brut.append(morceau)
                    tampon += morceau
                    tampon = re.sub(r"<think>.*?</think>", "", tampon, flags=re.S)
                    while True:  # une phrase complète, hors d'une citation ouverte, part tout de suite vers la voix
                        coupe = None
                        for m in FIN_PHRASE.finditer(tampon):
                            avant = tampon[:m.start()]
                            if avant.count("«") <= avant.count("»") and len(avant.strip()) >= 12:
                                coupe = m
                                break
                        if not coupe:
                            break
                        ph = _phrase_controlee(tampon[:coupe.start()].strip(), ps, cites, journal)
                        tampon = tampon[coupe.end():]
                        if ph:
                            premiere = premiere or round(time.time() - t0, 1)
                            dites.append(ph)
                            yield json.dumps({"phrase": ph}) + "\n"
            if tampon.strip():
                ph = _phrase_controlee(tampon.strip(), ps, cites, journal)
                if ph:
                    premiere = premiere or round(time.time() - t0, 1)
                    dites.append(ph)
                    yield json.dumps({"phrase": ph}) + "\n"
        except Exception as e:  # noqa: BLE001
            yield json.dumps({"erreur": f"Le modèle ne répond pas ({e.__class__.__name__})."}) + "\n"
        if not dites:
            ph = "Je n'ai pas trouvé de réponse claire dans mes sources. Tu peux reformuler ta question ?"
            dites.append(ph)
            yield json.dumps({"phrase": ph}) + "\n"
        yield json.dumps({"fin": True, "sources": [vue_source(k, ps[k - 1]) for k in sorted(cites) if 1 <= k <= len(ps)]}) + "\n"
        auditer(q.question, ps, "".join(brut), " ".join(dites),
                ["mode vocal", f"recherche {t_rech} s", f"première phrase {premiere} s", f"total {round(time.time() - t0, 1)} s"] + journal)

    return StreamingResponse(flux(), media_type="application/x-ndjson")


# ---------- Voix : transcription et lecture à voix haute, tout en local ----------

def catalogue():
    try:
        return json.loads(CATALOGUE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


# Prénoms affichés dans Temps de DIEU (le catalogue de voix, partagé avec d'autres projets, n'est pas modifié)
PRENOMS = {"awa": "Khadija · femme, chaleureuse", "aminata": "Aïcha · jeune femme, vive",
           "koffi": "Ibrahim · homme, posé et assuré", "papa-yao": "Oumar · conteur, voix grave",
           "claire": "Maryam · femme, narratrice douce", "julien": "Youssouf · homme, dynamique",
           "marc": "Bilal · homme, ton documentaire", "ines": "Fatima · femme, naturelle et souriante"}


@app.get("/api/voix")
def voix():
    return [{"id": k, "nom": PRENOMS.get(k, v["nom"])} for k, v in catalogue().items()]


@app.post("/api/transcrire")
async def transcrire(request: Request, rapide: int = 0):
    brut = await request.body()
    if not brut or len(brut) > 25_000_000:
        raise HTTPException(400, "Enregistrement vide ou trop long.")
    with tempfile.TemporaryDirectory(dir=AUDIO) as d:
        src, wav = Path(d) / "entree", Path(d) / "entree.wav"
        src.write_bytes(brut)
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "16000", str(wav)],
                           capture_output=True, timeout=60)
        if r.returncode:
            raise HTTPException(400, "Format audio illisible.")
        try:
            rep = requests.post(f"{VOIX_URL}/transcrire", json={"chemin": str(wav), "langue": "fr", **({"beam": 1} if rapide else {})}, timeout=180)
            rep.raise_for_status()
        except Exception as e:  # noqa: BLE001
            raise HTTPException(503, f"Service de transcription indisponible ({e.__class__.__name__}).")
    return {"texte": rep.json().get("texte", "")}


ARABE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+")


def texte_parle(t):
    t = t.replace("ﷺ", " sallallahou alayhi wa sallam ").replace("ﷻ", " azza wa jall ")
    t = ARABE.sub(" ", t)
    # translittérations (Wa ʿalaykum as-salâm wa raḥmatu-llâhi…) : lettres simples pour la voix
    t = t.replace("ʿ", "").replace("ʾ", "").replace("-llâh", "llâh").replace("-s-", "s ")
    t = re.sub(r"[âîû]", lambda m: {"â": "a", "î": "i", "û": "u"}[m.group(0)], t)   # ê, ô, é… du français conservés
    t = t.translate(str.maketrans("ḥṣḍṭẓḤṢḌṬẒ", "hsdtzHSDTZ"))
    t = re.sub(r"\[\d+\]", "", t)
    t = re.sub(r"[*_#>`]", "", t)
    t = re.sub(r"\bn°\s*", "numéro ", t)
    t = re.sub(r"(\d+):(\d+)", r"\1, verset \2", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


class Lecture(BaseModel):
    texte: str
    voix: str = "koffi"


@app.post("/api/lire")
def lire(l: Lecture):
    texte = texte_parle(l.texte)[:600]
    if not re.search(r"\w", texte):
        raise HTTPException(400, "Rien à lire.")
    cat = catalogue()
    v = cat.get(l.voix) or next(iter(cat.values()), None)
    if not v:
        raise HTTPException(503, "Aucune voix disponible.")
    cle = hashlib.sha1(f"{l.voix}|{texte}".encode()).hexdigest()[:20]
    sortie = AUDIO / f"{cle}.wav"
    if not sortie.exists():
        try:
            r = requests.post(f"{VOIX_URL}/tts", json={
                "texte": texte, "langue": "fr", "reference": v["fichier"], "reference_texte": v["texte"],
                "sortie": str(sortie), "graine": 7, "temperature": 0.7}, timeout=300)
            r.raise_for_status()
        except Exception as e:  # noqa: BLE001
            raise HTTPException(503, f"Service de voix indisponible ({e.__class__.__name__}).")
        # ménage : on garde les 300 derniers extraits
        vieux = sorted(AUDIO.glob("*.wav"), key=lambda p: p.stat().st_mtime)[:-300]
        for p in vieux:
            p.unlink(missing_ok=True)
    return FileResponse(sortie, media_type="audio/wav")


@app.get("/")
def index():
    # toujours revérifiée : une mise à jour de l'interface doit arriver tout de suite chez les visiteurs
    return FileResponse(ICI / "index.html", headers={"Cache-Control": "no-cache, must-revalidate"})


FICHIERS = {"manifest.webmanifest": "application/manifest+json", "icone.svg": "image/svg+xml",
            "icone-180.png": "image/png", "icone-192.png": "image/png", "icone-512.png": "image/png",
            "icone-48.png": "image/png", "logo-240.webp": "image/webp", "logo-officiel.png": "image/png",
            "temps-de-dieu.apk": "application/vnd.android.package-archive",
            "temps-de-dieu-1.0.1.apk": "application/vnd.android.package-archive",
            "temps-de-dieu-1.0.2.apk": "application/vnd.android.package-archive"}


@app.get("/{nom}")
def fichier(nom: str):
    if nom not in FICHIERS:
        raise HTTPException(404)
    # APK : jamais gardé en cache (une nouvelle version doit être servie tout de suite)
    cache = "no-store" if nom.endswith(".apk") else "public, max-age=86400"
    return FileResponse(ICI / nom, media_type=FICHIERS[nom], headers={"Cache-Control": cache})


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("TDD_PORT", 8200)))
