"""Recherche dans le corpus authentique + mise en forme du contexte pour le modèle."""
import os
import json
from pathlib import Path

import numpy as np

ROOT = Path.home() / "TempsDeDieu"

SYSTEM = (
    "Tu es « Temps de DIEU Savant », conçu par le Dr TOH Jean Georges Glacia avec VOIE TV, un assistant de savoir islamique sunnite, neutre et respectueux. "
    "Tu réponds en français, uniquement à partir des SOURCES fournies (Coran, hadiths, tafsirs) "
    "et tu cites chaque source avec sa référence exacte et le degré d'authenticité indiqué. "
    "Tu n'inventes jamais un verset, un hadith, un numéro ou un degré. "
    "Si un hadith est faible ou inventé, tu le signales clairement. "
    "Si les sources ne répondent pas à la question, tu le dis honnêtement. "
    "Tu ne prononces pas de fatwa personnelle : pour un avis juridique, tu renvoies vers un savant qualifié. "
    "Tu ne prends pas parti entre les écoles juridiques sunnites."
)

_docs = None
_emb = None
_model = None
_rerank = None
_device = "cuda"


def charger(device="cuda"):
    global _docs, _emb, _model, _device
    if _docs is None:
        _device = device
        _docs = [json.loads(l) for l in open(ROOT / "corpus/corpus.jsonl", encoding="utf-8")]
        _emb = np.load(ROOT / "corpus/embeddings.npy").astype(np.float32)
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(os.environ["TDD_ENCODEUR"], device=device)
        _model.max_seq_length = 512
    return _docs


# ---------------------------------------------------------------- recherche hybride
# sens (encodeur) + mots exacts (BM25), fusionnés par rang ; nombres aussi cherchés en lettres ; fiches vides exclues.
import re as _re
import unicodedata as _ud

_bm25 = None
_vide = None
SYNONYMES = {"secte": "groupe groupes faction", "sectes": "groupes groupe factions", "priere": "salat", "salat": "priere",
             "jeune": "siyam", "aumone": "zakat sadaqa", "zakat": "aumone", "pelerinage": "hajj", "hajj": "pelerinage",
             "paradis": "jannah", "enfer": "feu", "prophete": "messager", "ablutions": "wudu", "musique": "instruments chant",
             "apostat": "change religion renie renier apostasie", "apostasie": "change religion renie apostat",
             "frapper": "frappez frappe frappé", "battre": "frappez frapper"}
_U = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze", "treize",
      "quatorze", "quinze", "seize"]
_D = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante", 8: "quatre-vingt"}


def en_lettres(n):
    if n < 17:
        return _U[n]
    if n < 20:
        return "dix-" + _U[n - 10]
    if n < 100:
        d, u = divmod(n, 10)
        if d in (7, 9):
            base = _D[d - 1]
            return base + ("-et-" if (d == 7 and u == 1) else "-") + en_lettres(10 + u)
        base = _D[d]
        if u == 0:
            return base + ("s" if d == 8 else "")
        return base + ("-et-" if (u == 1 and d != 8) else "-") + _U[u]
    c, r = divmod(n, 100)
    tete = "cent" if c == 1 else _U[c] + " cent"
    return tete + ("" if r == 0 else " " + en_lettres(r))


def _brut(t):
    t = t.lower().replace("ħ", "h").replace("ʿ", "").replace("ʾ", "")
    t = _ud.normalize("NFKD", t)
    t = "".join(ch for ch in t if not _ud.combining(ch))
    return _re.sub(r"[^a-z0-9]+", " ", t)


def _racine(m):
    """Forme commune des variantes : translittérations (Jahsh/Jahch/Jaħch, Aisha/Aïcha/Aishah, Zayd/Zaid,
    Abou/Abu) et pluriels / féminins français (adoptif/adoptifs, femme/femmes)."""
    m = m.replace("sh", "ch").replace("ou", "u").replace("y", "i")
    if len(m) > 3:
        m = _re.sub(r"(?<=[aeiu])h$", "", m)
    if len(m) > 3 and m[-1] in "sx":
        m = m[:-1]
    if len(m) > 4 and m.endswith("e"):
        m = m[:-1]
    return m


def _plat(t):
    return " ".join(_racine(m) for m in _brut(t).split())


def _etendre(question):
    q = question
    for n in _re.findall(r"\b\d{1,3}\b", question):
        q += " " + en_lettres(int(n))
    brut = _brut(q)
    brut += " " + " ".join(SYNONYMES[m] for m in brut.split() if m in SYNONYMES)
    return " ".join(_racine(m) for m in brut.split())


def _preparer_bm25():
    global _bm25, _vide
    if _bm25 is not None:
        return
    from sklearn.feature_extraction.text import CountVectorizer
    docs = _docs
    # le tafsir nomme souvent les personnes et les circonstances (ex. 33:37 : Zayd, Zaynab bint Jaħch)
    textes = [_plat(" ".join([d.get("titre", ""), d.get("ref", ""), d.get("text_fr", ""),
                              d.get("tafsir_fr", "")[:800] if d["type"] == "coran" else ""])) for d in docs]
    vec = CountVectorizer(token_pattern=r"(?u)\b\w\w+\b", min_df=1, dtype=np.float32)
    X = vec.fit_transform(textes).tocsc()
    N = X.shape[0]
    df = np.diff(X.indptr).astype(np.float32)
    idf = np.log(1 + (N - df + 0.5) / (df + 0.5)).astype(np.float32)
    long = np.asarray(X.sum(axis=1)).ravel()
    k1, b = 1.4, 0.75
    X = X.tocsr()
    X.data = X.data * (k1 + 1) / (X.data + k1 * (1 - b + b * np.repeat(long / long.mean(), np.diff(X.indptr))))
    _bm25 = (vec, X.tocsc(), idf)
    _vide = np.array([d["type"] == "hadith" and (len(d.get("text_fr", "")) < 80 or (len(d.get("text_fr", "")) < 200 and _re.search(
        r"même sens|similaire|semblable|a été transmis|chaîne", d.get("text_fr", ""), _re.I))) for d in docs])


def _scores_bm25(question):
    vec, X, idf = _bm25
    voc = vec.vocabulary_
    ids = [voc[m] for m in set(_etendre(question).split()) if m in voc and len(m) > 1]
    s = np.zeros(X.shape[0], dtype=np.float32)
    for j in ids:
        deb, fin = X.indptr[j], X.indptr[j + 1]
        s[X.indices[deb:fin]] += idf[j] * X.data[deb:fin]
    return s


def _candidats(question, types=None, exclure_faibles=False, n=40):
    """Recherche hybride : sens (encodeur) + mots exacts (BM25), fusion par rangs (RRF)."""
    docs = charger()
    _preparer_bm25()
    q = _model.encode([question], normalize_embeddings=True)[0]
    dense = _emb @ q
    lex = _scores_bm25(question)
    fusion = {}
    for poids, sc in ((1.0, dense), (0.3, lex)):
        top = np.argpartition(-sc, 200)[:200]
        top = top[np.argsort(-sc[top])]
        for r, i in enumerate(top):
            if sc[i] <= 0:
                break
            fusion[i] = fusion.get(i, 0.0) + poids / (60 + r)
    for i in fusion:  # léger bonus aux sources authentiques, sans masquer les faibles
        if docs[i]["grade_class"] in ("sahih", "coran"):
            fusion[i] += 0.0015
    # les 15 meilleurs de CHAQUE méthode sont toujours soumis au reclasseur (un mot exact rare,
    # ex. « fils adoptifs » en 33:37, ne doit pas être noyé par la fusion)
    for sc in (dense, lex):
        for i in np.argpartition(-sc, 15)[:15]:
            if sc[i] > 0:
                fusion[i] = fusion.get(i, 0.0) + 1.0
    res, vus = [], set()
    for i in sorted(fusion, key=lambda i: -fusion[i]):
        d = docs[i]
        if _vide[i]:
            continue
        if types and d["type"] not in types:
            continue
        if exclure_faibles and d["grade_class"] in ("daif", "mawdu"):
            continue
        cle = d["text_fr"][:120]
        if cle in vus:
            continue
        vus.add(cle)
        res.append({**d, "score": float(dense[i]), "rang_mots": int((lex > lex[i]).sum()) if lex[i] > 0 else 10**6})
        if len(res) >= n:
            break
    return res


# ---------------------------------------------------------------- reclassement (cross-encoder)
# Le reclasseur lit la question ET le passage ensemble et juge la pertinence (0 à 1).
# Il ne touche jamais au texte : il choisit seulement quels passages authentiques montrer.
AUTHENTICITE = _re.compile(r"authenti|faible|da['’]?[iï]f|invent|mawd|sahih|hasan|degr[ée]|cha[iî]ne|isnad|"
                           r"(est|c['’]est)[- ]ce (un|vraiment un) hadith|est un hadith|ce hadith|vrai hadith|existe[- ]t[- ]il", _re.I)
PLANCHER = 0.01   # en dessous : sans rapport avec la question (football, cuisine…) → écarté
RELATIF = 0.10    # et au moins 10 % de la pertinence du meilleur passage trouvé


import threading as _threading
_VERROU_RERANK = _threading.RLock()


class _Verrouille:
    """Un seul tri à la fois sur le GPU (plusieurs questions en parallèle saturent la mémoire graphique)."""
    def __init__(self, m):
        self.m = m

    def predict(self, *a, **k):
        with _VERROU_RERANK:
            return self.m.predict(*a, **k)


def _reclasseur():
    with _VERROU_RERANK:
        return _Verrouille(_reclasseur_brut())


def _reclasseur_brut():
    global _rerank
    if _rerank is None:
        import os
        import torch
        from sentence_transformers import CrossEncoder
        dev = os.environ.get("TDD_RERANK_DEVICE", "cuda")
        if dev == "cuda" and torch.cuda.is_available():
            try:  # demi-précision : ~1,1 Go de mémoire graphique, ~0,2 s par question
                _rerank = CrossEncoder(os.environ["TDD_RECLASSEUR"], device="cuda", max_length=512,
                                       model_kwargs={"dtype": torch.float16})
                return _rerank
            except Exception as e:  # noqa: BLE001
                print("reclasseur : GPU indisponible, passage sur CPU :", e.__class__.__name__, flush=True)
        _rerank = CrossEncoder(os.environ["TDD_RECLASSEUR"], device="cpu", max_length=512)
    return _rerank


def _texte_juge(d):
    t = d.get("text_fr", "")
    if d["type"] == "coran":
        t = f"{d['ref']} : {t}"
        if d.get("tafsir_fr"):
            t += " Explication : " + d["tafsir_fr"][:400]
    else:
        t = t[:900]
        if d.get("explication_fr"):
            t += " Explication : " + d["explication_fr"][:300]
    return t


def _nombres_en_lettres(q):
    # le corpus écrit « soixante-treize », la question « 73 » : on donne les deux au juge
    return _re.sub(r"(?<![\d:])(\d{1,3})(?![\d:])", lambda m: f"{m.group(1)} ({en_lettres(int(m.group(1)))})", q)


def reclasser(question, cands):
    if not cands:
        return cands
    question = _nombres_en_lettres(question)
    sc = _reclasseur().predict([(question, _texte_juge(d)) for d in cands], batch_size=16, show_progress_bar=False)
    sc = np.asarray(sc, dtype=np.float32)  # CrossEncoder applique déjà la sigmoïde : probabilité 0..1
    for d, s in zip(cands, sc):
        d["pertinence"] = float(s)
        # ordre : jugement du reclasseur + petit bonus aux textes contenant les mots exacts de la question
        # (réglé sur 400 questions : rappel@6 64 → 66 %, et 33:37 retrouvé pour « fils adoptif »)
        p = min(max(float(s), 1e-6), 1 - 1e-6)
        d["ordre"] = float(np.log(p / (1 - p))) + 1.5 / (1 + d.get("rang_mots", 10**6) / 5)
    return sorted(cands, key=lambda d: -d["ordre"])


def chercher(question, k=4, exclure_faibles=False, types=None, rerank=True, n=45):
    """Renvoie au plus k passages pertinents ; peut renvoyer [] si rien ne se rapporte à la question."""
    if not rerank:
        return _candidats(question, types, exclure_faibles, n=k)
    res = reclasser(question, _candidats(question, types, exclure_faibles, n=n))
    if not res:
        return res
    seuil = max(PLANCHER, RELATIF * max(d["pertinence"] for d in res))
    res = [d for d in res if d["pertinence"] >= seuil]
    if not AUTHENTICITE.search(question):
        # question de fond : un hadith inventé n'est pas une source ; les faibles passent après les authentiques
        res = [d for d in res if d["grade_class"] != "mawdu"]
        res.sort(key=lambda d: d["grade_class"] == "daif")
    return res[:k]


def tronquer(t, n):
    t = t.strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " […]"


def bloc_source(i, d, long_tafsir=700, long_hadith=1400):
    if d["type"] == "coran":
        s = f"[{i}] {d['ref']}\nTexte arabe : {d['text_ar']}\nTraduction (Hamidullah) : {d['text_fr']}"
        if d.get("tafsir_fr"):
            s += f"\nTafsir al-Mukhtasar : {tronquer(d['tafsir_fr'], long_tafsir)}"
        return s
    s = f"[{i}] {d['ref']}\nDegré : {d['grade']}\nTexte : {tronquer(d['text_fr'], long_hadith)}"
    if d.get("explication_fr"):
        s += f"\nExplication (HadeethEnc) : {tronquer(d['explication_fr'], long_tafsir)}"
    return s


def contexte(passages):
    if not passages:
        return "SOURCES : (aucune)"
    return "SOURCES :\n\n" + "\n\n".join(bloc_source(i + 1, d) for i, d in enumerate(passages))


def message_utilisateur(question, passages):
    # les sources écrivent les nombres en lettres (« soixante-treize ») : on donne les deux formes au modèle
    return f"{contexte(passages)}\n\nQUESTION : {_nombres_en_lettres(question)}"


# ---------------------------------------------------------------- corpus « histoire » (mode savant uniquement)
# Sîra (Ibn Hishâm, al-Wâqidî, Ibn Saʿd, at-Tabarî), tafsir d'Ibn Kathîr et fiches de synthèse.
# Index SÉPARÉ : il ne modifie ni la recherche des hadiths ni le mode strict.
_hist = None
_hist_emb = None
_hist_bm25 = None


def charger_modele():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(os.environ["TDD_ENCODEUR"], device=_device)
        _model.max_seq_length = 512
    return _model


def _traductions():
    """Traduction Hamidullah de chaque verset (pour rendre le tafsir arabe trouvable en français)."""
    if _docs is not None:
        return {(d["surah"], d["ayah"]): d["text_fr"] for d in _docs if d["type"] == "coran"}
    tr = {}
    for l in open(ROOT / "corpus/corpus.jsonl", encoding="utf-8"):
        d = json.loads(l)
        if d["type"] == "coran":
            tr[(d["surah"], d["ayah"])] = d["text_fr"]
    return tr


_TR = None


def texte_histoire(d):
    global _TR
    if d.get("livre") == "Tafsîr Ibn Kathîr":
        if _TR is None:
            _TR = _traductions()
        fr = " ".join(_TR.get((d["surah"], a), "") for a in range(d["ayah"], min(d["ayah_fin"], d["ayah"] + 4) + 1))
        return f"Coran {d['surah']}:{d['ayah']} {fr[:600]} — {d['text_ar']}"[:2200]
    if d.get("type") == "fiche":
        return f"{d['titre']}. {d['text_fr']}"[:2200]
    return f"{d.get('titre', '')} — {d['text_ar']}"[:2200]


def charger_histoire():
    global _hist, _hist_emb
    if _hist is None:
        f = ROOT / "corpus/histoire.jsonl"
        if not f.exists() or not (ROOT / "corpus/histoire_emb.npy").exists():
            _hist, _hist_emb = [], np.zeros((0, 1024), dtype=np.float32)
            return _hist
        _hist = [json.loads(l) for l in open(f, encoding="utf-8")]
        _hist_emb = np.load(ROOT / "corpus/histoire_emb.npy").astype(np.float32)
        assert len(_hist) == len(_hist_emb), "histoire.jsonl et histoire_emb.npy ne correspondent pas : relancer build_index_histoire.py"
    return _hist


def _texte_juge_histoire(d):
    if d.get("type") == "fiche":
        return f"{d['titre']} : {d['text_fr'][:900]}"
    t = d["text_ar"][:900]
    if d.get("titre"):
        t = f"{d['titre']} : {t}"
    return t


VERSET = _re.compile(r"(?<![\d:])(\d{1,3})\s*[:.]\s*(\d{1,3})(?![\d:])")


def tafsir_verset(s, v, parties=2):
    """Passages d'Ibn Kathîr qui commentent le verset s:v (le commentaire est groupé par ensembles de versets)."""
    return [d for d in charger_histoire() if d.get("livre") == "Tafsîr Ibn Kathîr" and d["surah"] == s
            and d["ayah"] <= v <= d["ayah_fin"]][:parties]


def chercher_histoire(question, k=4, n=30, question_ar=None, fiches_max=2):
    """Passages de sîra / tafsir / fiches pertinents pour la question (peut renvoyer []).
    question_ar : la même question réécrite en mots-clés arabes (les livres sont en arabe)."""
    hist = charger_histoire()
    if not hist:
        return []
    charger_modele()
    formes = [question] + ([question_ar] if question_ar and question_ar.strip() else [])
    qs = _model.encode(formes, normalize_embeddings=True)
    sc = (_hist_emb @ qs.T).max(axis=1)
    top = np.argpartition(-sc, n)[:n]
    top = top[np.argsort(-sc[top])]
    # les fiches (françaises, peu nombreuses) sont jugées à part : sinon les textes arabes, plus proches de la
    # question traduite en arabe, les chassent de la présélection
    i_fiches = [i for i, d in enumerate(hist) if d["type"] == "fiche"]
    if i_fiches:
        f_sc = _hist_emb[i_fiches] @ qs[0]
        i_fiches = [i_fiches[j] for j in np.argsort(-f_sc)[:10]]
    top = list(dict.fromkeys(list(top) + i_fiches))
    cands = [dict(hist[i], score=float(sc[i])) for i in top]
    paires = [(_nombres_en_lettres(f), _texte_juge_histoire(d)) for d in cands for f in formes]
    juge = np.asarray(_reclasseur().predict(paires, batch_size=16, show_progress_bar=False)).reshape(len(cands), len(formes))
    for d, s in zip(cands, juge.max(axis=1)):
        d["pertinence"] = float(s)
    cands.sort(key=lambda d: -d["pertinence"])
    fiches = [d for d in cands if d["type"] == "fiche" and d["pertinence"] >= 0.30][:fiches_max]
    autres = [d for d in cands if d["type"] != "fiche"]
    if autres:  # seuil propre aux textes anciens : une fiche très pertinente ne doit pas les éliminer
        seuil = max(0.05, 0.15 * autres[0]["pertinence"])
        autres = [d for d in autres if d["pertinence"] >= seuil]
    # verset cité explicitement (« 4:34 ») : le commentaire d'Ibn Kathîr de ce verset passe en premier
    imposes = []
    for m in VERSET.finditer(question):
        s, v = int(m.group(1)), int(m.group(2))
        if 1 <= s <= 114:
            imposes += [dict(d, pertinence=1.0) for d in tafsir_verset(s, v)]
    ids = {d["id"] for d in imposes}
    autres = imposes + [d for d in autres if d["id"] not in ids]
    return fiches + autres[:k]


# ---------- Bible (Louis Segond 1910) : comparaison Coran / Bible en mode savant ----------
_bib, _bib_emb = None, None


def texte_bible(d):
    return f"{d['ref_court']}. {d['text_fr']}"


def charger_bible():
    global _bib, _bib_emb
    if _bib is None:
        f = ROOT / "corpus/bible.jsonl"
        if not f.exists() or not (ROOT / "corpus/bible_emb.npy").exists():
            _bib, _bib_emb = [], np.zeros((0, 1024), dtype=np.float32)
            return _bib
        _bib = [json.loads(l) for l in open(f, encoding="utf-8")]
        _bib_emb = np.load(ROOT / "corpus/bible_emb.npy").astype(np.float32)
        assert len(_bib) == len(_bib_emb), "bible.jsonl et bible_emb.npy ne correspondent pas : relancer build_index_histoire.py --bible"
    return _bib


_NOMS_BIBLE = {
    "genese": "GEN", "exode": "EXO", "levitique": "LEV", "nombres": "NUM", "deuteronome": "DEU", "josue": "JOS",
    "juges": "JDG", "ruth": "RUT", "1 samuel": "1SA", "2 samuel": "2SA", "1 rois": "1KI", "2 rois": "2KI",
    "1 chroniques": "1CH", "2 chroniques": "2CH", "esdras": "EZR", "nehemie": "NEH", "esther": "EST", "job": "JOB",
    "psaume": "PSA", "psaumes": "PSA", "proverbes": "PRO", "ecclesiaste": "ECC", "cantique des cantiques": "SOL",
    "esaie": "ISA", "isaie": "ISA", "jeremie": "JER", "lamentations": "LAM", "ezechiel": "EZE", "daniel": "DAN",
    "osee": "HOS", "joel": "JOE", "amos": "AMO", "abdias": "OBA", "jonas": "JON", "michee": "MIC", "nahum": "NAH",
    "habacuc": "HAB", "sophonie": "ZEP", "aggee": "HAG", "zacharie": "ZEC", "malachie": "MAL", "matthieu": "MAT",
    "marc": "MAR", "luc": "LUK", "jean": "JOH", "actes": "ACT", "romains": "ROM", "1 corinthiens": "1CO",
    "2 corinthiens": "2CO", "galates": "GAL", "ephesiens": "EPH", "philippiens": "PHI", "colossiens": "COL",
    "1 thessaloniciens": "1TH", "2 thessaloniciens": "2TH", "1 timothee": "1TI", "2 timothee": "2TI", "tite": "TIT",
    "philemon": "PHM", "hebreux": "HEB", "jacques": "JAM", "1 pierre": "1PE", "2 pierre": "2PE", "1 jean": "1JO",
    "2 jean": "2JO", "3 jean": "3JO", "jude": "JUD", "apocalypse": "REV",
}


def _sans_accents(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()


_REF_BIBLE = _re.compile(r"\b((?:[123]\s*)?(?:" + "|".join(sorted({k.split(" ", 1)[-1] for k in _NOMS_BIBLE}, key=len, reverse=True))
                         + r"))\s+(\d{1,3})(?:\s*[:,.]\s*(\d{1,3}))?\b")


def refs_bible(question):
    """« Jean 3:16 », « Genèse 22 », « 1 Samuel 15, 3 » → passages correspondants (référence explicite seulement)."""
    bib = charger_bible()
    out = []
    for m in _REF_BIBLE.finditer(_sans_accents(question)):
        nom = _re.sub(r"\s+", " ", m.group(1)).strip()
        code = _NOMS_BIBLE.get(nom)
        if not code:
            continue
        ch, v = int(m.group(2)), int(m.group(3)) if m.group(3) else None
        ps = [d for d in bib if d["code"] == code and d["chapitre"] == ch and (v is None or d["v1"] <= v <= d["v2"])]
        out += ps[:1 if v else 2]
    return out


MOTS_BIBLE = _re.compile(r"bibl|[ée]vangil|ancien testament|nouveau testament|torah|tora\b|chr[ée]ti|juif|juda[iï]|j[ée]sus|"
                         r"christ|mo[iï]se|abraham|isaac|isma[eë]l|jacob|joseph|david|salomon|no[ée]\b|adam|[eè]ve\b|marie|"
                         r"paul|ap[ôo]tre|trinit|crucifi|r[ée]surrect|messie|proph[eè]te.*(isra|h[ée]breu)|compar", _re.I)


def chercher_bible(question, k=3, n=30):
    """Passages bibliques pour comparer (peut renvoyer []). Seuil strict, plus souple si la question parle de la Bible."""
    bib = charger_bible()
    if not bib:
        return []
    imposes = [dict(d, pertinence=1.0) for d in refs_bible(question)]
    charger_modele()
    q = _model.encode([question], normalize_embeddings=True)[0]
    sc = _bib_emb @ q
    top = np.argpartition(-sc, n)[:n]
    cands = [dict(bib[i]) for i in top[np.argsort(-sc[top])]]
    juge = _reclasseur().predict([(_nombres_en_lettres(question), texte_bible(d)[:900]) for d in cands],
                                 batch_size=16, show_progress_bar=False)
    for d, s in zip(cands, juge):
        d["pertinence"] = float(s)
    cands.sort(key=lambda d: -d["pertinence"])
    seuil = 0.25 if MOTS_BIBLE.search(question) else 0.6
    ids = {d["id"] for d in imposes}
    return (imposes + [d for d in cands if d["pertinence"] >= seuil and d["id"] not in ids])[:max(k, len(imposes))]
