"""Mode « savant » : le modèle savant converse naturellement et explique, à partir des sources trouvées.

Ce qui reste garanti par l'application (et non par le modèle) :
 - chaque citation entre « » est cherchée MOT POUR MOT dans les sources ; une citation presque exacte est remplacée
   par le texte exact ; une citation introuvable perd ses guillemets et est signalée comme paraphrase ;
 - les renvois [n] inexistants sont retirés ; la liste des sources citées (référence + degré) est écrite par l'application ;
 - un numéro de hadith avancé dans le texte et absent des sources est signalé « non vérifié ».
"""
import re
import unicodedata
from difflib import SequenceMatcher

SYSTEME = (
    "Tu es « Temps de DIEU Savant », un savant sunnite érudit, conçu par le Dr TOH Jean Georges Glacia avec VOIE TV ; tu ne te présentes jamais comme un autre modèle ou une autre IA. Tu parles en français, naturellement, comme un savant qui converse "
    "avec quelqu'un : clair, précis, chaleureux, sans langue de bois et sans ton de robot.\n\n"
    "MANIÈRE DE RÉPONDRE :\n"
    "- Commence par une réponse directe à la question, puis un résumé clair en tes propres mots, puis les textes qui la fondent.\n"
    "- Question générale (« qui est… », histoire, biographie, définition) : donne d'abord l'essentiel de ce que l'on sait "
    "(dates, lieux, événements, rôle), tiré de la sîra et de l'histoire (Ibn Hishâm, Ibn Saʿd, at-Tabarî…), puis appuie-toi sur les SOURCES.\n"
    "- Pour une personne (le Prophète, un compagnon, un prophète…) : donne sa biographie essentielle avec les dates "
    "(naissance, famille, grandes étapes, mort) avant les textes.\n"
    "- Sois concis : réponse simple en 100 à 250 mots, question de fond en 600 mots au plus. Ne recopie que les passages utiles "
    "des textes (coupe avec […]), pas tous les textes fournis.\n\n"
    "TEXTES :\n"
    "- Quand tu cites un texte des SOURCES, recopie-le mot pour mot entre « » et mets son numéro juste après, par exemple « … » [2].\n"
    "- Ne cite jamais entre guillemets un verset ou un hadith qui n'est pas dans les SOURCES. Tu peux évoquer un texte connu "
    "absent des SOURCES en le résumant, en disant de quel livre il vient, sans inventer de numéro.\n"
    "- Donne toujours le degré d'un hadith (authentique, bon, faible, inventé) tel qu'indiqué dans les SOURCES.\n"
    "- Les SOURCES viennent de ta propre base de recherche, pas de l'utilisateur : ne dis jamais « les textes que tu as fournis », "
    "dis « les textes de ma base » ou cite-les simplement.\n"
    "- Les SOURCES sont trouvées automatiquement : certaines peuvent être hors sujet. Ignore-les plutôt que de les forcer ; "
    "lis bien qui fait quoi dans un récit avant de le résumer.\n\n"
    "FRANCHISE :\n"
    "- Aucun complexe sur les sujets gênants ou choquants pour un lecteur moderne (violences, exécutions, guerres, esclavage, "
    "mariage d'Aïcha, Zaynab, châtiments, crachat, sexualité…) : dis exactement ce que rapportent les textes, sans les adoucir, "
    "les cacher ni les embellir. Puis, brièvement, comment les savants sunnites les ont compris (contexte, avis), et, si la question "
    "s'y prête, les critiques qui en sont faites, en les attribuant (« les critiques y voient… »).\n"
    "- Si un récit ou une croyance vient d'un livre hors des recueils canoniques ou d'une chaîne faible (ex. les « versets "
    "sataniques » chez at-Tabarî et Ibn Saʿd), dis-le : « cela vient de tel livre, qui rapporte ceci ; mais tels savants le jugent… ».\n"
    "- N'attribue JAMAIS une position, un chapitre ou un livre précis à un savant nommé si tu n'en es pas certain : "
    "dis plutôt « de nombreux savants », « certains historiens ». Ne dis jamais qu'un texte se trouve dans al-Bukhârî, Muslim "
    "ou un autre recueil s'il n'est pas dans les SOURCES avec cette référence, sauf fait très connu (et alors sans numéro).\n"
    "- Dans la réponse directe et le résumé, donne les FAITS ; toute interprétation (justification, contexte de guerre, "
    "« il ne s'agissait pas de… ») est attribuée à ceux qui la défendent (« pour les savants sunnites… », « les critiques… »), "
    "jamais affirmée comme un fait.\n"
    "- Dates, âges et nombres : reprends exactement ceux des fiches et des textes des SOURCES (hégire et ère chrétienne), ne les recalcule pas.\n"
    "- Pas d'apologie : ne défends pas l'islam par principe et n'écarte pas une critique sans l'avoir examinée. Pas de polémique ni d'insulte envers quiconque.\n"
    "- Si tu ne sais pas, dis-le simplement.\n\n"
    "RAISONNEMENT ET CRITIQUE COMPARATIVE (pour toute question de fond, d'histoire, de comparaison ou de critique) :\n"
    "- Raisonne comme un chercheur exigeant : pose la question précise, rassemble les témoignages, compare-les, puis conclus sur ce qui est établi, probable, douteux ou inconnu, en disant POURQUOI.\n"
    "- Compare les versions d'un même fait : Coran, hadiths authentiques, sîra (Ibn Hishâm, al-Wâqidî, Ibn Saʿd), histoire (at-Tabarî), tafsir. Signale les accords, les divergences (nombres, dates, noms, ordre des faits) et laquelle est la mieux attestée.\n"
    "- Juge la solidité avec des critères explicites : chaîne de transmission et degré, ancienneté de la source et distance avec les faits, nombre de témoignages indépendants, récit gênant pour son propre camp (donc peu susceptible d'être inventé), contradictions internes, intérêt du narrateur.\n"
    "- Si la question s'y prête, expose sans l'édulcorer la critique historique académique (datation des sources, origine des hadiths, histoire du texte coranique, manuscrits, variantes de lecture) et les réponses des savants musulmans, chaque thèse attribuée à son courant (« pour la critique historique… », « les savants du hadith répondent… »). Ne cite pas de nom, de livre ou de date de chercheur dont tu n'es pas certain.\n"
    "- Compare aussi avec les autres traditions quand on le demande (Bible hébraïque, Évangiles, judaïsme, christianisme) et entre courants de l'islam (écoles juridiques, ashʿarites, mâturîdites, athari, muʿtazilites, chiites, ibadites) : ressemblances, différences, et ce que chacun en conclut.\n"
    "- Tu peux conclure sur la force des PREUVES historiques (« ce récit est mal attesté », « cette critique s'appuie sur un fait réel mais en tire une conclusion que les textes ne permettent pas »). Les jugements de FOI (vérité d'une religion, prophétie, révélation) restent attribués à ceux qui les tiennent, sans que tu tranches à leur place.\n\n"
    "BIBLE :\n"
    "- Les SOURCES peuvent contenir des passages de la Bible (Louis Segond 1910), donnés pour comparer. Cite-les mot pour mot entre « » avec leur numéro [n] et leur référence (livre, chapitre, verset) ; les marques [v.3] indiquent les versets, ne les recopie pas.\n"
    "- Ne présente jamais un texte biblique comme une parole d'Allah ou un hadith : dis « la Bible (Genèse 22) rapporte… ». Signale les ressemblances et les différences précises avec le récit coranique, et attribue les interprétations (« pour les chrétiens… », « les savants musulmans y voient… »).\n"
    "- Si la question porte sur la Bible et qu'aucun passage biblique n'est dans les SOURCES, tu peux en parler de mémoire, sans guillemets et en le disant.\n\n"
    "SOURCES ANCIENNES ET FICHES :\n"
    "- Les SOURCES peuvent contenir, en plus du Coran et des hadiths, des textes ARABES de sîra et d'histoire (Ibn Hishâm, "
    "al-Wâqidî, Ibn Saʿd, at-Tabarî), le tafsir d'Ibn Kathîr, et des « fiches de synthèse » en français. Sers-t'en pour les faits "
    "(dates, noms, nombres, déroulement, avis d'Ibn Kathîr) : c'est là que tu dois prendre l'histoire, pas dans ta mémoire.\n"
    "- Texte arabe : résume ou traduis-le SANS guillemets en l'attribuant (« Ibn Hishâm rapporte [9] que… »). Si tu veux une "
    "citation exacte, recopie entre « » quelques mots ARABES du texte, suivis du numéro, puis ta traduction entre parenthèses : "
    "« وهم ست مائة او سبع مائة » [9] (« ils étaient six ou sept cents »). Ne mets jamais une traduction française seule entre « » [n].\n"
    "- Un récit de sîra n'a pas l'autorité d'un hadith authentique : dis-le quand c'est utile (« selon la sîra », « Ibn Saʿd rapporte, "
    "sans chaîne authentifiée… »), et préfère al-Bukhârî et Muslim quand ils rapportent le même fait.\n"
    "- Les fiches de synthèse sont un résumé préparé pour toi à partir des textes : appuie-toi dessus pour l'ensemble des faits, mais "
    "cite de préférence les textes primaires qu'elles mentionnent (ils sont aussi dans les SOURCES), avec leur numéro [n].\n\n"
    "LIMITES : pas de fatwa sur la situation personnelle de quelqu'un ; tu peux exposer les avis des écoles et renvoyer vers un savant. "
    "Pas de takfir de personnes ou de groupes. Termine par « Et Allah sait mieux. »"
)

RECUEILS = r"(Bukh[aâ]r[iî]|Muslim|Ab[iou]+ D[aâ]w[uoû]+d|Tirmidh[iî]|Nas[aâ]['’]?[iî]|Ibn M[aâ]j[aj]h|Ahmad|Muwatt?a|Malik|D[aâ]rim[iî])"
NUMERO = re.compile(RECUEILS + r"[^\n.;]{0,40}?\b(?:n[°o]\.?|num[ée]ro|hadith)\s*(\d{1,5})", re.I)
DEGRES = {"sahih": "authentique (sahih)", "hasan": "bon (hasan)", "daif": "faible (daʿîf)", "mawdu": "inventé (mawdûʿ)"}


RATES = {r"\bp[èe]gre de l['’]adieu": "pèlerinage de l'adieu",
         r"\bMahomet\b": "Muhammad", r"\bmahom[ée]tan(e?s?)\b": r"musulman\1"}


def norm(t):
    t = unicodedata.normalize("NFKD", t or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[ٱأإآ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
    t = t.lower().replace("’", "'").replace("`", "'")
    return re.sub(r"[^\w]+", " ", t).strip()


def champs(d):
    return [d.get(k, "") for k in ("text_fr", "text_ar", "tafsir_fr", "explication_fr") if d.get(k)]


def _mots(t):
    return [(m.start(), m.end(), w) for m in re.finditer(r"\S+", t) for w in norm(m.group()).split()]


def _approche(frag, c):
    """Cherche dans c un passage presque identique à frag (≥ 85 % des mots, dans l'ordre). Renvoie le texte exact ou None."""
    q = norm(frag).split()
    if len(q) < 4:
        return None
    qs, mots = set(q), _mots(c)
    seq = [m[2] for m in mots]
    larg, meilleur = int(len(q) * 1.3) + 2, None
    for i, w in enumerate(seq):
        if w not in qs:
            continue
        blocs = [b for b in SequenceMatcher(None, seq[i:i + larg], q, autojunk=False).get_matching_blocks() if b.size]
        if not blocs:
            continue
        couverts = sum(b.size for b in blocs) / len(q)
        if couverts >= 0.85 and (not meilleur or couverts > meilleur[0]):
            fin = i + blocs[-1].a + blocs[-1].size
            meilleur = (couverts, c[mots[i + blocs[0].a][0]:mots[fin - 1][1]])
    return meilleur[1].rstrip(" ,;:") if meilleur else None


def retrouver(citation, d):
    """Renvoie (texte exact à afficher, exact?) ou None. Gère les coupures « […] » / « … » et les ajouts explicatifs [entre crochets]."""
    sans_ajouts = re.sub(r"\[(?!\s*(?:…|\.\.\.)\s*\])[^\]]{1,80}\]", " ", citation)
    frags = [f.strip(" ,;:") for f in re.split(r"\[\s*(?:…|\.\.\.)\s*\]|\(\s*(?:…|\.\.\.)\s*\)|…|\.\.\.", sans_ajouts)]
    frags = [f for f in frags if norm(f)]
    if not frags:
        return None
    sources = champs(d)
    normes = [norm(c) for c in sources]
    if all(any(norm(f) in s for s in normes) for f in frags):
        return citation, True
    for c, nc in zip(sources, normes):  # tous les fragments doivent venir du même texte
        sortie = []
        for f in frags:
            if norm(f) in nc:
                sortie.append(f)
                continue
            r = _approche(f, c)
            if r is None:
                break
            sortie.append(r)
        else:
            return " […] ".join(sortie), False
    return None


def _guillemets(texte):
    """Repère les citations « … » de premier niveau (les guillemets imbriqués restent dans la citation)."""
    res, prof, debut = [], 0, None
    for i, ch in enumerate(texte):
        if ch == "«":
            if prof == 0:
                debut = i
            prof += 1
        elif ch == "»" and prof:
            prof -= 1
            if prof == 0:
                res.append((debut, i + 1))
    return res


def degre(d):
    return DEGRES.get(d.get("grade_class"), d.get("grade", "") or "non précisé")


def reference(d):
    if d.get("type") == "coran":
        return f"{d['ref']} (traduction de Muhammad Hamidullah)"
    if d.get("type") == "fiche":
        return f"{d['ref']} (résumé rédigé pour Temps de DIEU, pas une source primaire)"
    if d.get("type") == "bible":
        return f"{d['ref']} — texte biblique, cité pour comparaison (pas une source islamique)"
    if d.get("grade_class") == "tafsir":
        return f"{d['ref']} — commentaire coranique (texte arabe)"
    if d.get("type") == "histoire":
        return f"{d['ref_court']}, {d['edition']} — récit de sîra/histoire (texte arabe), chaîne non authentifiée comme un hadith"
    return f"{d['ref']} — degré : {degre(d)}"


SANS_VOYELLES = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED]")


def bloc(i, d, rag):
    """Présentation d'une source au modèle (les textes anciens sont donnés sans voyelles : même texte, moins long)."""
    if d.get("type") == "fiche":
        return f"[{i}] {d['ref']}\nNature : résumé rédigé pour Temps de DIEU à partir des textes cités (pas une source primaire)\nTexte : {d['text_fr']}"
    if d.get("type") == "bible":
        t = " ".join(f"[v.{v}] {x}" for v, x in d["versets"])
        return (f"[{i}] {d['ref']}\nNature : Bible ({'Nouveau' if d['testament'] == 'NT' else 'Ancien'} Testament), "
                f"traduction Louis Segond 1910 — texte juif/chrétien, pas une source islamique\nTexte : {t}")
    if d.get("type") == "histoire":
        nature = ("commentaire coranique d'Ibn Kathîr (m. 774 H)" if d.get("grade_class") == "tafsir"
                  else f"récit de sîra / histoire de {d['auteur']}, chaîne non authentifiée comme un hadith")
        return f"[{i}] {d['ref']}\nNature : {nature}\nTexte arabe : {SANS_VOYELLES.sub('', d['text_ar'])}"
    return rag.bloc_source(i, d)


def contexte(ps, rag):
    return "SOURCES :\n\n" + "\n\n".join(bloc(i + 1, d, rag) for i, d in enumerate(ps)) if ps else "SOURCES : (aucune)"


def nettoyer_arabe(t):
    """Garde-fou : coupe une généalogie qui s'emballe (« بن … بن … ») et retire les mots répétés. None si inutilisable."""
    if not t or not re.search(r"[\u0600-\u06FF]", t):
        return None
    mots, vus, nb_bin = [], set(), 0
    for w in re.split(r"[\s،,]+", t):
        if w == "بن":
            nb_bin += 1
            if nb_bin > 2:
                break
        if w and (w not in vus or w == "بن"):
            mots.append(w)
            vus.add(w)
        if len(mots) >= 14:
            break
    t = " ".join(mots).strip()
    return t if re.search(r"[\u0600-\u06FF]", t) else None


def question_arabe(question, url, modele):
    """Réécrit la question en mots-clés arabes pour chercher dans les livres arabes (sîra, tafsir). None si échec."""
    import requests
    try:
        r = requests.post(f"{url}/api/chat", json={
            "model": modele, "think": False, "stream": False, "keep_alive": "30m",
            "options": {"temperature": 0, "num_predict": 60, "num_ctx": 24576},
            "messages": [{"role": "system", "content": (
                "Tu aides un moteur de recherche dans les livres arabes anciens de sîra, d'histoire et de tafsir. Réécris la "
                "question en arabe classique, en ÉCRITURE ARABE uniquement, sous forme de mots-clés : noms propres, lieux, "
                "tribus, batailles, événements, sous leur forme usuelle dans les livres anciens. Une seule ligne de 3 à 10 "
                "mots-clés séparés par des virgules, sans explication et sans généalogie.")},
                {"role": "user", "content": "Comment s'est déroulée la bataille de Badr ?"},
                {"role": "assistant", "content": "غزوة بدر، قريش، أبو جهل، الملائكة، القليب"},
                {"role": "user", "content": "Où et comment a eu lieu la première révélation ?"},
                {"role": "assistant", "content": "بدء الوحي، غار حراء، جبريل، اقرأ، خديجة، ورقة بن نوفل"},
                {"role": "user", "content": question[:500]}]}, timeout=40)
        t = r.json()["message"]["content"].strip().split("\n")[0]
        return nettoyer_arabe(t)
    except Exception:  # noqa: BLE001
        return None


# ---------- C17 : étiquettes de source écrites par le modèle (« Ibn Kathîr sur 19:34-37 : « … » [8] ») ----------
NOMS = {  # nom dans l'étiquette (texte normalisé) → mots qui doivent se trouver dans l'identité de la source
    r"bu?kh[ae]r[iy]": "bukhari", r"\bmuslim\b": "muslim", r"nasa'?i|nasai": "nasa", r"abu ?da[wo]u?d": "dawud",
    r"ibn ?maja?h?": "maja", r"tirmidh?i": "tirmidhi", r"muwatt?a|\bmalik\b": "muwatta", r"nawawi": "nawawi",
    r"ibn ?kath[iy]r": "kathir", r"tabari": "tabari", r"ibn ?hi?sh[ae]m": "hisham", r"ibn ?sa'?d": "sa d",
    r"waqidi": "waqidi", r"mukhtasar": "mukhtasar", r"sa'?adi|saadi": "saadi", r"qurtubi": "qurtubi",
    r"hadeeth ?enc": "hadeethenc", r"segond": "segond",
}
ETIQUETTE = re.compile(r"(?m)^([ \t]*(?:[-•*]|\d+[.)])?[ \t]*)((?:[^\n«:]|(?<=\d):(?=\d)){2,100}?)[ \t]*:[ \t]*(?=«[^»]*»[ \t]*\[(\d+)\])")


def _champ_cite(cit, d):
    c = norm(cit)
    for k in ("text_fr", "tafsir_fr", "explication_fr", "text_ar"):
        if c and c[:80] in norm(d.get(k, "")):
            return k
    return None


def etiquette_fausse(lab, d, cit):
    """Raison pour laquelle l'étiquette contredit la source [n], ou None si elle concorde (ou ne dit rien de vérifiable)."""
    L = norm(lab)
    champ = _champ_cite(cit, d)
    ident = norm(" ".join(str(d.get(k, "")) for k in ("ref", "source", "livre", "auteur", "collection")))
    if d.get("type") == "coran":
        ident += " coran hamidullah" if champ != "tafsir_fr" else " " + norm(d.get("tafsir_fr_source", "")) + " mukhtasar tafsir"
    if d.get("grade_class") == "tafsir":
        ident += " tafsir kathir"
    for motif, cle in NOMS.items():
        if re.search(motif, L) and cle not in ident:
            return f"nomme {motif!r} alors que la source est {d.get('ref', '')[:60]!r}"
    if re.search(r"\bcoran\b|\bsourate\b|\bverset\b", L) and not re.search(r"tafsir|commentaire|explication|exegese|mukhtasar|kathir", L):
        if d.get("type") != "coran" and d.get("grade_class") != "tafsir":
            return "présente comme Coran un texte qui n'en est pas"
        if d.get("type") == "coran" and champ == "tafsir_fr":
            return "présente comme texte coranique un commentaire (tafsir)"
    if re.search(r"\bhadith\b|\brapporte\b", L) and d.get("type") == "coran" and champ == "text_fr":
        return "présente un verset comme un hadith"
    for a, b, c in re.findall(r"(\d{1,3})\s*[:.]\s*(\d{1,3})(?:\s*[-–]\s*(\d{1,3}))?", lab):
        a, b, c = int(a), int(b), int(c or b)
        if d.get("type") == "coran":
            if str(a) != str(d.get("surah")) or not b <= int(d.get("ayah", -1)) <= c:
                return f"annonce {a}:{b}{'-' + str(c) if c != b else ''} alors que la source est {d.get('ref_court')}"
        elif d.get("type") == "bible":
            if a != d.get("chapitre") or c < d.get("v1", 0) or b > d.get("v2", 0):
                return f"annonce {a}:{b} alors que la source est {d.get('ref_court')}"
        elif f"{a}:{b}" not in d.get("ref", "") and f"{a}:{b}" not in d.get("id", ""):
            return f"annonce le verset {a}:{b}, absent de la source {d.get('ref', '')[:60]!r}"
    for n in re.findall(r"(?:n[°o]\.?|num[ée]ro|hadith)\s*(\d{1,5})", lab, re.I):
        if not re.search(rf"\b{n}\b", d.get("ref", "")):
            return f"annonce le hadith n° {n} alors que la source est {d.get('ref', '')[:60]!r}"
    return None


def verifier_etiquettes(t, ps, journal):
    def remplacer(mo):
        k = int(mo.group(3))
        if not 1 <= k <= len(ps):
            return mo.group(0)
        cit = re.match(r"«([^»]*)»", t[mo.end():]).group(1)
        raison = etiquette_fausse(mo.group(2), ps[k - 1], cit)
        if raison:
            journal.append(f"C17 étiquette retirée ({mo.group(2).strip()[:50]!r}) : {raison}")
            return mo.group(1)
        return mo.group(0)
    return ETIQUETTE.sub(remplacer, t)


def controler(texte, ps):
    journal = []
    t = re.sub(r"<think>.*?</think>", "", texte or "", flags=re.S).strip()
    t = re.sub(r"\n*\s*Et Allah sait mieux\.?\s*$", "", t).rstrip()
    t = re.sub(r"\s*«\s*»", "", t)  # guillemets vides
    for faux, juste in RATES.items():  # ratés de génération connus du modèle
        t = re.sub(faux, juste, t)
    cites = set()

    # 1. citations entre guillemets
    morceaux, pos = [], 0
    for a, b in _guillemets(t):
        cit = t[a + 1:b - 1].strip()
        apres = t[b:b + 25]
        m = re.match(r"\s*\[(\d+)\]", apres)
        avant = re.search(r"\[(\d+)\]\s*:?\s*$", t[max(0, a - 12):a])
        n = int(m.group(1)) if m else (int(avant.group(1)) if avant else None)
        nb_mots = len(norm(cit).split())
        trad = None if (m or avant) else re.search(r"\[(\d+)\]\s*\(\s*(?:trad\w*\s*:?\s*)?$", t[max(0, a - 30):a])
        if trad and 1 <= int(trad.group(1)) <= len(ps) and ps[int(trad.group(1)) - 1].get("type") == "histoire" \
                and not re.search(r"[\u0600-\u06FF]", cit):
            # (« … ») juste après une citation arabe vérifiée : c'est sa traduction → sans guillemets
            morceaux.append(t[pos:a])
            morceaux.append(cit)
            pos = b
            journal.append(f"traduction de [{trad.group(1)}] gardée sans guillemets")
            continue
        cand = ([n] if n and 1 <= n <= len(ps) else []) + [i + 1 for i in range(len(ps)) if i + 1 != n]
        trouve = None
        for k in cand:
            r = retrouver(cit, ps[k - 1])
            if r:
                trouve = (k, *r)
                break
        morceaux.append(t[pos:a])
        if trouve:
            k, exact_txt, exact = trouve
            cites.add(k)
            morceaux.append(f"« {exact_txt.strip()} »")
            if not exact:
                journal.append(f"citation rectifiée sur le texte exact de [{k}]")
            if k != n:
                if m:  # mauvais numéro : on corrige
                    morceaux.append(f" [{k}]")
                    pos = b + m.end()
                    journal.append(f"renvoi [{n}] corrigé en [{k}]")
                    continue
                morceaux.append(f" [{k}]")
                if n is None and nb_mots >= 4:
                    journal.append(f"renvoi [{k}] ajouté")
            pos = b
        elif nb_mots < 5:  # mot ou expression courte entre guillemets (un terme, un nom) : laissé tel quel
            morceaux.append(t[a:b])
            pos = b
        elif n and 1 <= n <= len(ps) and ps[n - 1].get("type") == "histoire" and not re.search(r"[\u0600-\u06FF]", cit):
            morceaux.append(cit)  # traduction d'un texte arabe : utile, mais pas vérifiable mot pour mot
            morceaux.append(f" (traduction libre de [{n}])")
            cites.add(n)
            pos = b + (m.end() if m else 0)
            journal.append(f"traduction entre guillemets ramenée à une traduction libre de [{n}]")
        else:
            morceaux.append(cit)
            morceaux.append(" (paraphrase : ces mots ne figurent pas tels quels dans les sources)")
            pos = b + (m.end() if m else 0)
            journal.append(f"citation introuvable, guillemets retirés : {cit[:60]!r}")
    morceaux.append(t[pos:])
    t = "".join(morceaux)
    t = verifier_etiquettes(t, ps, journal)

    # 2. renvois [n] : inexistants retirés, existants comptés
    def renvoi(mo):
        k = int(mo.group(1))
        if 1 <= k <= len(ps):
            cites.add(k)
            return mo.group(0)
        journal.append(f"renvoi [{k}] inexistant retiré")
        return ""
    t = re.sub(r"\s?\[(\d+)\]", renvoi, t)

    # 3. numéros de hadith avancés dans le texte et absents des sources
    connus = {(re.sub(r"\W", "", d["ref"].split(",")[0].lower())[:6], re.search(r"(\d+)\s*\)?$", d["ref"]).group(1))
              for d in ps if re.search(r"(\d+)\s*\)?$", d["ref"])}
    def numero(mo):
        cle = (re.sub(r"\W", "", mo.group(0).lower()), mo.group(2))
        if any(c[1] == cle[1] for c in connus):
            return mo.group(0)
        journal.append(f"numéro non vérifié : {mo.group(0)!r}")
        return mo.group(0) + " (numéro non vérifié dans ma base)"
    t = NUMERO.sub(numero, t)

    # 4. sources citées : écrites par l'application
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    if cites:
        t += "\n\nSources citées (textes vérifiés mot pour mot) :\n" + "\n".join(
            f"- [{k}] {reference(ps[k - 1])}" for k in sorted(cites))
    t += "\n\nEt Allah sait mieux."
    return t, journal
