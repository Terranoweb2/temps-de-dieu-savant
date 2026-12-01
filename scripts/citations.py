"""Contrôle strict des réponses de « Temps de DIEU » contre les sources fournies.

Règle : rien ne s'affiche comme citation, référence ou degré sans être vérifié contre le corpus.

C1  citation détachée « > ... »      : texte exact de la source, sinon le « > » est retiré
C2  citation entre guillemets « ... » : texte exact de la source, sinon les guillemets sont retirés
C3  numéro de hadith (n° X)           : doit être celui d'une source fournie, sinon « référence non vérifiée »
C4  référence de verset (X:Y)         : doit être celle d'une source fournie, sinon « référence non vérifiée »
C5  degré annoncé (sahih, faible…)    : doit être celui du corpus, sinon correction ajoutée
C6  hadith faible ou inventé cité     : avertissement ajouté s'il n'est pas signalé
C7  renvois [n]                       : supprimés s'ils sortent des sources fournies
C8  « il n'existe aucun hadith… »     : ramené à « les sources que j'ai retrouvées ne contiennent aucun… »
S   mode strict (par défaut)         : les phrases rédigées par le modèle sont retirées, sauf les phrases d'honnêteté
                                        (sources muettes, faiblesse d'un hadith, renvoi vers un savant) ; restent les textes vérifiés
C10 référence de chaque citation       : écrite par l'application d'après le corpus (degré compris) ;
                                        un verset cité en arabe seul reçoit sa traduction
C11 question sur le sens d'un texte   : explication des savants ajoutée telle quelle (tafsir al-Mukhtasar, HadeethEnc)
C9  question de licite / illicite     : le modèle ne rédige rien lui-même ; seuls les textes vérifiés (citation exacte +
                                        référence) sont affichés, encadrés d'une phrase fixe et d'un renvoi vers un savant
"""
import re
from difflib import SequenceMatcher

CHAMPS = ("text_ar", "text_fr", "tafsir_fr", "explication_fr")
DIACRITIQUES = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
SEUIL = 0.82
NON_VERIFIE = " [référence non vérifiée]"

MOTS_FORTS = re.compile(r"sahih|authenti|\bhasan\b", re.I)
MOTS_FAIBLES = re.compile(r"da['’ʿ]?[iî]f|faible|mawd[uû]|invent|forg|apocryph", re.I)
NOMS_RECUEILS = re.compile(r"sahih\s+(al-|d'|d’)?\s*[A-Za-zÀ-ÿ'’-]+", re.I)
FAIBLES = {"daif", "mawdu"}


# ---------------------------------------------------------------- normalisation

def leger(t):
    t = t.lower().replace("**", "").replace("*", "")
    t = re.sub(r"[‐-―]", "-", t)
    t = re.sub(r"[   ]", " ", t)
    t = re.sub(r"[’‘`´]", "'", t)
    t = re.sub(r"[«»“”„\"]", '"', t)
    t = t.replace("…", "...")
    return re.sub(r"\s+", " ", t).strip()


def fort(t):
    t = DIACRITIQUES.sub("", leger(t))
    t = t.replace("ٱ", "ا").replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def morceaux(texte):
    """Fenêtres candidates : suites de 1 à 4 phrases consécutives, plus le texte entier."""
    phrases = [p for p in re.split(r"(?<=[.!?؟;:])\s+", texte.strip()) if p]
    vus = {texte.strip()}
    for i in range(len(phrases)):
        for n in range(1, 5):
            if i + n <= len(phrases):
                vus.add(" ".join(phrases[i:i + n]))
    return vus


TAG = "\x00"


def etiquette(i, champ, texte):
    return f"{TAG}{i}|{champ}{TAG}{texte.strip()}"


def degre_court(d):
    return d.get("grade_fr") or d.get("grade", "")


# ---------------------------------------------------------------- contrôle

FIQH = re.compile(r"\b(halal|haram|licite|illicite|permis|interdit|autoris|obligatoire|makruh|r[ée]prouv|"
                  r"ai[- ]je le droit|puis[- ]je|est[- ]ce que je peux|dois[- ]je|faut[- ]il|a[- ]t[- ]on le droit|"
                  r"est[- ]il permis|est[- ]ce permis|divorc|h[ée]ritage|fatwa)", re.I)
SAVANT = re.compile(r"savant|imam|mufti|[ée]rudit|sp[ée]cialiste", re.I)
CONSEIL = ("Ta situation personnelle peut changer la réponse, et les savants peuvent avoir des avis différents : "
           "pour un avis adapté à ton cas, consulte un savant ou un imam qualifié.")
ENTETE_FIQH = ("Je ne donne pas d'avis juridique (fatwa). Voici les textes que j'ai retrouvés en lien avec ta question, "
               "cités mot pour mot avec leur référence et leur degré. Leur application à ton cas relève d'un savant.")
REFERENCE = re.compile(r"^\s*\(.*\)\s*$|hadith n°|fiche hadeethenc|^\s*\(?coran,|traduction de|^\s*selon le tafsir", re.I)
CONSIGNE_FIQH = ("Cette question porte sur ce qui est permis ou interdit. Ne réponds pas par oui ou par non et ne tranche pas : "
                 "présente fidèlement ce que disent les sources fournies, signale les divergences possibles entre savants, "
                 "et renvoie vers un savant qualifié pour un avis adapté.")


# Phrases d'honnêteté autorisées en mode strict : formules PRÉCISES uniquement (un mot isolé comme « faible »
# ou « demandé » ne suffit pas : « la faiblesse de l'esprit des femmes » ou « Allah a demandé… » sont de la synthèse).
META = re.compile(
    r"\bsources?\b[^.]{0,40}\bne\b[^.]{0,30}\b(r[ée]pond|contien|trait|mentionn|parl|abord)|ne rel[eè]ve pas|"
    r"consult\w*\s+(un|une|des)\s+(savant|imam|mufti)|savants? qualifi|"
    r"allah sait mieux|^voici (le|les)\b|"
    r"\b(hadith|texte|propos|formulation)s?\s+(demand[ée]|cit[ée] dans (ta|la) question)|"
    r"\b(est|sont|jug[ée]s?|consid[ée]r[ée]s?|class[ée]s?|d[ée]clar[ée]s?)\s+(comme\s+)?(faibles?|da['’]?[iî]f|invent[ée]s?|forg[ée]s?|mawd[uû]['’]?)\b|"
    r"\bhadiths?\s+(faibles?|invent[ée]s?|forg[ée]s?)\b|\bd['’]inventer\b|"
    r"temps de dieu|\bje suis (un|une) assistant|je ne (sais|trouve|peux)|je n['’]ai\b|reformule|hors de mon domaine|"
    r"pas couverte|ne prononce|avis juridique|fatwa", re.I)
ECHO = re.compile(r"\btu (renvoies|r[ée]ponds|cites|n['’]inventes|ne prends|ne prononces)\b|uniquement à partir des sources fournies", re.I)
REFORMULER = "Tu peux reformuler ta question avec d'autres mots, ou consulter un savant qualifié."
REPLI = "Les sources que j'ai retrouvées ne permettent pas de répondre avec certitude à cette question. Tu peux la reformuler, ou consulter un savant qualifié."
SENSIBLE = re.compile(r"\bqui (avait|a) raison\b|\bentre (ali|aïcha|aisha|mu['’]?[aâ]wiy)|mu['’]?[aâ]wiy|mécréant|kafir|k[aâ]fir|takf[iî]r|"
                      r"apostat|chiite|chi['’]ite|soufi|salafi|wahhab|ahmadi|égaré|deviant|déviant|secte", re.I)
from rag import AUTHENTICITE  # noqa: E402
ABSENCE = re.compile(r"\bne\s+(contien|r[ée]pond|trait|mentionn|parl|abord|indiqu|autoris)\w*\s+(pas|aucun|rien)|\baucun(e)?\s+(hadith|texte|verset|source|indication|preuve)|"
                     r"\bpas de (hadith|texte|verset)|\bn['’]existe pas|\bje n['’]ai (rien )?(trouv|retrouv)", re.I)
PROCHE = 0.80   # pertinence (reclasseur) à partir de laquelle un passage est montré même si le modèle ne l'a pas cité
INTRO_REFERENCE = "Textes de référence sur ce sujet, cités mot pour mot :"
INTRO_PROCHE = ("Voici le texte le plus proche de ta question que j'ai retrouvé, cité mot pour mot. "
                "Lis-le dans son contexte ; pour son application, consulte un savant qualifié.")
INTRO_STRICTE = "Voici les textes que j'ai retrouvés à ce sujet, cités mot pour mot :"


def est_fiqh(question):
    return bool(FIQH.search(question or ""))


class Controle:
    def __init__(self, passages, question="", strict=True):
        self.strict = strict
        self.prose_retiree = False
        self.fiqh = est_fiqh(question)
        self.veut_sens = bool(re.search(r"\bsens\b|signifi|explique|explication|interpr[ée]t|tafsir|que veut dire|commentaire|"
                                        r"enseignement|le[çc]on", question or "", re.I))
        self.deja_vues = set()
        self.explique = set()
        self.premiere = True
        self.ps = passages
        self.textes = [(i, c, d.get(c, "")) for i, d in enumerate(passages) for c in CHAMPS if d.get(c)]
        self.cites = set()          # indices des passages effectivement cités
        self.signales = set()       # passages faibles dont la faiblesse est mentionnée
        self.texte_fort = (not AUTHENTICITE.search(question or "")) and any(
            d.get("impose") or (d.get("pertinence", 0) >= PROCHE and d.get("grade_class") not in FAIBLES) for d in passages)
        self.journal = []           # corrections faites (pour l'évaluation)
        self.versets = {(d.get("surah"), d.get("ayah")) for d in passages if d.get("type") == "coran"}
        self.nums = {}
        for i, d in enumerate(passages):
            for n in re.findall(r"n°\s*(\d+)", d.get("ref", "")):
                self.nums.setdefault(n, []).append(i)

    # -- C1 / C2 : retrouver le texte exact
    def retrouver(self, cite):
        coeur = cite.strip().strip('"«»“” ').rstrip(".…").strip()
        if len(coeur) < 12:
            self.champ = None
            return "court", None, None
        cl = leger(coeur)
        for i, c, t in self.textes:
            if cl in leger(t):
                self.champ = c
                return "exact", i, None
        cf, meilleur, score, qui, champ = fort(coeur), None, 0.0, None, None
        for i, c, t in self.textes:
            for m in morceaux(t):
                mf = fort(m)
                if not mf or abs(len(mf) - len(cf)) > max(40, len(cf)):
                    continue
                s = SequenceMatcher(None, cf, mf, autojunk=False).ratio()
                if s > score:
                    meilleur, score, qui, champ = m.strip(), s, i, c
        if meilleur and score >= SEUIL:
            self.champ = champ
            return "corrige", qui, meilleur
        self.champ = None
        return "absent", None, None

    def citation_bloc(self, ligne):
        contenu = re.sub(r"^\s*>\s?", "", ligne)
        contenu = re.sub(r"\s*\[\d+\]\s*$", "", contenu).rstrip()
        etat, i, exact = self.retrouver(contenu)
        if etat == "court":
            return ligne, None
        if etat == "exact":
            self.cites.add(i)
            return etiquette(i, self.champ, contenu.strip()), i
        if etat == "corrige":
            self.cites.add(i)
            self.journal.append("C1 citation corrigée")
            return etiquette(i, self.champ, exact), i
        self.journal.append("C1 citation non retrouvée (guillemets retirés)")
        if self.strict:
            return "", None
        return self.ligne_texte(contenu.strip()), None

    def citations_en_ligne(self, ligne):
        def repl(m):
            ouv, txt, fer = m.group(1), m.group(2), m.group(3)
            etat, i, exact = self.retrouver(txt)
            if etat == "court":
                return m.group(0)
            if etat == "exact":
                self.cites.add(i)
                return m.group(0)
            if etat == "corrige":
                self.cites.add(i)
                self.journal.append("C2 citation corrigée")
                return f"{ouv}{exact.strip().strip('«»“”\" ')}{fer}"
            self.journal.append("C2 citation non retrouvée (guillemets retirés)")
            return txt.strip()
        ligne = re.sub(r"(«\s*)([^»]{12,}?)(\s*»)", repl, ligne)
        ligne = re.sub(r"(“)([^”]{12,}?)(”)", repl, ligne)
        ligne = re.sub(r'(")([^"]{12,}?)(")', repl, ligne)
        return ligne

    # -- C3 / C5 : numéros et degrés
    def passages_de_ligne(self, ligne):
        trouves = []
        for n in re.findall(r"n°\s*(\d+)", ligne):
            cands = self.nums.get(n, [])
            if len(cands) > 1:  # même numéro dans deux recueils : on départage par le nom du recueil
                cands = [i for i in cands if leger(self.ps[i]["ref"].split(",")[0]) in leger(ligne)] or cands
            trouves += cands
        for k in re.findall(r"\[(\d+)\]", ligne):
            if 1 <= int(k) <= len(self.ps):
                trouves.append(int(k) - 1)
        return list(dict.fromkeys(trouves))

    def nuancer(self, ligne):
        """C8 : pas d'affirmation d'absence absolue (le modèle ne voit que les sources fournies)."""
        avant = ligne
        ligne = re.sub(r"\bil n['’]existe (?:pas de|aucun) (hadiths?|versets?|preuves?|textes?)( authentiques?)?",
                       lambda m: f"les sources que j'ai retrouvées ne contiennent aucun {m.group(1)}{m.group(2) or ''}",
                       ligne, flags=re.I)
        ligne = re.sub(r"\baucun (hadith|verset|texte)( authentique)? ne (confirme|rapporte|mentionne|atteste|dit|prouve)",
                       lambda m: f"les sources que j'ai retrouvées ne contiennent pas de {m.group(1)}{m.group(2) or ''} qui {m.group(3)}",
                       ligne, flags=re.I)
        if ligne != avant:
            ligne = re.sub(r"(^|[.!?]\s+)les sources", lambda m: m.group(1) + "Les sources", ligne)
            self.journal.append("C8 affirmation d'absence nuancée")
        return ligne

    def ligne_texte(self, ligne):
        # C7 : renvois hors bornes
        def puce(m):
            if 1 <= int(m.group(1)) <= len(self.ps):
                return m.group(0)
            self.journal.append("C7 renvoi supprimé")
            return ""
        ligne = re.sub(r"\[(\d+)\]", puce, ligne)

        # C8 : pas d'affirmation d'absence absolue (le modèle ne voit que les sources fournies)
        avant = ligne
        ligne = re.sub(r"\bil n['’]existe (?:pas de|aucun) (hadiths?|versets?|preuves?|textes?)( authentiques?)?",
                       lambda m: f"les sources que j'ai retrouvées ne contiennent aucun {m.group(1)}{m.group(2) or ''}",
                       ligne, flags=re.I)
        ligne = re.sub(r"\baucun (hadith|verset|texte)( authentique)? ne (confirme|rapporte|mentionne|atteste|dit|prouve)",
                       lambda m: f"les sources que j'ai retrouvées ne contiennent pas de {m.group(1)}{m.group(2) or ''} qui {m.group(3)}",
                       ligne, flags=re.I)
        if ligne != avant:
            ligne = re.sub(r"(^|[.!?]\s+|,\s+)les sources", lambda m: m.group(1) + ("Les" if m.group(1) in ("",) or m.group(1).strip() in ".!?" else "les") + " sources", ligne)
            self.journal.append("C8 affirmation d'absence nuancée")
        ligne = self.citations_en_ligne(ligne)

        # C3 : numéros de hadith inconnus
        def num(m):
            if m.group(1) in self.nums:
                return m.group(0)
            self.journal.append("C3 numéro non vérifié")
            return m.group(0) + NON_VERIFIE
        ligne = re.sub(r"n°\s*(\d+)", num, ligne)

        # C4 : références de versets inconnues (X:Y ou « sourate X … verset Y »)
        def vers(m):
            s, a = int(m.group(1)), int(m.group(2))
            if (s, a) in self.versets or not (1 <= s <= 114):
                return m.group(0)
            self.journal.append("C4 verset non vérifié")
            return m.group(0) + NON_VERIFIE
        ligne = re.sub(r"(?<![\d:])(\d{1,3})\s?:\s?(\d{1,3})(?![\d:])", vers, ligne)
        ligne = re.sub(r"sourate\s+(\d{1,3})\b[^\n\d]{0,40}?versets?\s+(\d{1,3})\b(?!\s?[-–à])", vers, ligne, flags=re.I)

        # C5 : degré annoncé contre degré du corpus
        sans_noms = NOMS_RECUEILS.sub(" ", ligne)
        dit_fort, dit_faible = bool(MOTS_FORTS.search(sans_noms)), bool(MOTS_FAIBLES.search(sans_noms))
        ajouts = []
        for i in self.passages_de_ligne(ligne):
            d = self.ps[i]
            if d.get("type") != "hadith":
                continue
            classe = d.get("grade_class")
            if classe in FAIBLES and dit_faible:
                self.signales.add(i)
            if classe in FAIBLES and dit_fort and not dit_faible:
                ajouts.append(f"Correction : selon le corpus, le hadith [{i + 1}] ({d['ref']}) est jugé {degre_court(d)}, et non authentique ({d.get('grade', '')}).")
                self.signales.add(i)
                self.journal.append("C5 degré corrigé (annoncé authentique)")
            elif classe in ("sahih", "hasan") and dit_faible and not dit_fort:
                ajouts.append(f"Correction : selon le corpus, le hadith [{i + 1}] ({d['ref']}) est jugé {degre_court(d)} ({d.get('grade', '')}).")
                self.journal.append("C5 degré corrigé (annoncé faible)")
        if ajouts:
            ligne = ligne + "\n\n" + "\n".join(ajouts)
        return ligne

    def ligne(self, ligne):
        if self.fiqh:
            return self.ligne_fiqh(ligne)
        # référence d'une citation en double : retirée avec elle
        if getattr(self, "sauter_ref", False):
            self.sauter_ref = False
            if REFERENCE.search(ligne.strip()) and len(ligne) < 400:
                return None
        if self.strict and not ligne.lstrip().startswith(">"):
            t = self.nuancer(ligne.strip())
            if t and not re.match(r"^\(.*\)$", t):
                # citations glissées dans une phrase : vérifiées puis détachées (C2 en mode strict)
                blocs = []
                motif = r"«\s*([^»]{12,}?)\s*»|“([^”]{12,}?)”|\"([^\"]{12,}?)\""

                def detacher(m):
                    txt = next(g for g in m.groups() if g)
                    etat, i, exact = self.retrouver(txt)
                    if etat in ("exact", "corrige"):
                        self.cites.add(i)
                        blocs.append(etiquette(i, self.champ, txt if etat == "exact" else exact))
                        self.journal.append("C2 citation détachée")
                        return " "
                    if len(txt) < 30:  # nom propre, expression courte : laissé tel quel
                        return txt
                    self.journal.append("C2 citation non retrouvée (retirée)")
                    return " "
                reste = re.sub(motif, detacher, t)
                phrases = [ph for ph in re.split(r"(?<=[.!?:])\s+", reste) if ph.strip()]
                garde = [ph.strip() for ph in phrases if META.search(ph) and not re.search(r"[«»“”]|\bdit\s*:|:\s*$", ph)
                         and not ECHO.search(ph) and len(ph.strip()) > 15]
                if self.texte_fort:  # « les sources ne contiennent pas… » alors qu'un texte très pertinent existe : faux
                    avant_abs = len(garde)
                    garde = [ph for ph in garde if not ABSENCE.search(ph)]
                    if len(garde) < avant_abs:
                        self.journal.append("C13 affirmation d'absence contredite par un texte très pertinent (retirée)")
                if len(garde) < len(phrases):  # phrase voisine retirée : pas de liaison orpheline (« donc », « ainsi »…)
                    garde = [re.sub(r"\s+(donc|ainsi|alors|par conséquent)\b", "",
                                    re.sub(r"^(donc|ainsi|alors|par conséquent|c['’]est pourquoi|cependant|toutefois|mais|en effet)\s*,?\s*",
                                           "", ph, flags=re.I), count=1, flags=re.I) for ph in garde]
                garde = [ph[:1].upper() + ph[1:] for ph in garde]
                # C16 : phrase d'invitation à reformuler écrite librement par le modèle → formule fixe (pas de promesse
                # inventée du type « attendre que j'aie accès à la source »)
                garde = [REFORMULER if re.search(r"reformul", ph, re.I) and ph != REFORMULER else ph for ph in garde]
                garde = [ph for k, ph in enumerate(garde) if ph != REFORMULER or REFORMULER not in garde[:k]]
                if len(garde) < len(phrases):
                    self.prose_retiree = True
                    self.journal.append("S phrase de synthèse retirée")
                if not garde and not blocs:
                    return None
                return "\n".join(([" ".join(garde)] if garde else []) + blocs)
        if ligne.lstrip().startswith(">"):
            l, i = self.citation_bloc(ligne)
            if l.startswith(TAG):
                cle = fort(l.split(TAG)[2])
                if len(cle) > 30:
                    if cle in self.deja_vues:
                        self.journal.append("doublon retiré")
                        self.sauter_ref = True
                        return None
                    self.deja_vues.add(cle)
            return l
        return self.ligne_texte(ligne)

    def ligne_fiqh(self, ligne):
        """Mode jurisprudence : seules les citations vérifiées sont gardées ; la référence et le degré
        sont écrits par l'application à partir du corpus (jamais par le modèle)."""
        t = ligne.strip()
        if not t.startswith(">"):
            if t:
                self.journal.append("C9 ligne retirée (fiqh)")
            return None
        contenu = re.sub(r"^\s*>\s?", "", t)
        contenu = re.sub(r"\s*\[\d+\]\s*$", "", contenu).rstrip()
        etat, i, exact = self.retrouver(contenu)
        if etat not in ("exact", "corrige"):
            self.journal.append("C9 ligne retirée (fiqh)")
            return None
        cle = (i, self.champ)
        if cle in self.deja_vues:  # même source déjà affichée
            return None
        self.deja_vues.add(cle)
        self.cites.add(i)
        if self.ps[i].get("type") == "hadith":
            self.signales.add(i)  # le degré est affiché dans la référence
        if etat == "corrige":
            self.journal.append("C1 citation corrigée")
        return etiquette(i, self.champ, contenu if etat == "exact" else exact)

    def ouverture(self):
        return (ENTETE_FIQH + "\n\n") if self.fiqh else ""

    # -- C6 : avertissements finaux
    def conclusion(self, texte_complet):
        notes = []
        for i in sorted(self.cites):
            d = self.ps[i]
            if d.get("grade_class") in FAIBLES and i not in self.signales:
                notes.append(f"Avertissement : dans ce recueil, le passage [{i + 1}] ({d['ref']}) est jugé {degre_court(d)} "
                             f"({d.get('grade', '')}). Seul, il ne suffit pas comme preuve.")
                self.journal.append("C6 avertissement ajouté")
        if self.fiqh:
            if not self.cites:
                notes.append("Je n'ai retrouvé aucun texte qui réponde directement à cette question.")
            notes.append(CONSEIL)
            notes.append("Et Allah sait mieux.")
        return ("\n\n" + "\n".join(notes)) if notes else ""


# ---------------------------------------------------------------- relecture de la synthèse (R1, R2)
_NOMBRES = None


def _table_nombres():
    global _NOMBRES
    if _NOMBRES is None:
        from rag import en_lettres
        mots = {en_lettres(n): n for n in range(3, 1001)}
        motif = "|".join(sorted((re.escape(m).replace("\\-", "[- ]").replace("\\ ", "[- ]") for m in mots), key=len, reverse=True))
        _NOMBRES = (mots, re.compile(r"(?<![\w-])(" + motif + r")(?![\w-])", re.I))
    return _NOMBRES


def nombres(t):
    mots, rx = _table_nombres()
    t2 = re.sub(r"n°\s*[\d.]+|\[\d+\]|\b\d{1,3}\s?:\s?\d{1,3}\b|sourates?\s+\d+|versets?\s+\d+(?:\s*(?:et|à|-|–)\s*\d+)?"
                r"|hadiths?\s+\d+", " ", t, flags=re.I)
    res = {int(x) for x in re.findall(r"(?<![\d.,])(\d{1,6})(?![\d.,]\d)", t2)}
    for m in rx.finditer(t2.lower()):
        cle = re.sub(r"[- ]", "-", m.group(1).lower())
        for k, v in mots.items():
            if re.sub(r"[- ]", "-", k) == cle:
                res.add(v)
                break
    return res


NEGATION = re.compile(r"\bne\s+(?:mentionne|parle|contient|cite|[ée]voque|pr[ée]cise|dit)\s+(?:pas|rien|aucun)", re.I)


def relire(texte, ctrl, question=""):
    """Phrases de synthèse : retire celles qui avancent un nombre absent des sources citées (R1)
    ou qui nient ce que montre une citation (R2)."""
    cites = [ctrl.ps[i] for i in sorted(ctrl.cites)]
    if not cites:
        return texte
    corpus_cite = " ".join(d.get(c, "") for d in cites for c in CHAMPS)
    connus = nombres(corpus_cite) | nombres(question)
    for d in ctrl.ps:  # numéros de référence (vérifiés à part par C3 / C4)
        connus |= {int(x) for x in re.findall(r"\d+", d.get("ref", ""))}
    corpus_fort = fort(corpus_cite)
    sortie = []
    for l in texte.split("\n"):
        t = l.strip()
        if not t or t.startswith(">") or re.match(r"^\(.*\)$", t) or t.startswith(("Avertissement", "Correction", "Et Allah", "Traduction", "Selon le tafsir")):
            sortie.append(l)
            continue
        phrases = re.split(r"(?<=[.!?])\s+", l)
        gardees = []
        for ph in phrases:
            inconnus = {n for n in nombres(ph) if n not in connus and n > 2}
            if inconnus:
                ctrl.journal.append(f"R1 phrase retirée (nombre non sourcé : {sorted(inconnus)})")
                continue
            if NEGATION.search(ph):
                objets = re.findall(r"[«\"“]\s*([^»\"”]{2,80}?)\s*[»\"”]", ph) + [str(n) for n in nombres(ph)]
                if any(fort(o) and fort(o) in corpus_fort for o in objets) or (nombres(ph) & nombres(corpus_cite)):
                    ctrl.journal.append("R2 phrase retirée (contredit une citation)")
                    continue
            gardees.append(ph)
        nouvelle = " ".join(gardees).strip()
        if nouvelle or not l.strip():
            sortie.append(nouvelle)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(sortie)).strip()


def reference(c, i, sorte, avec_traduction):
    d = c.ps[i]
    k = f"[{i + 1}] "
    if sorte == "tafsir_fr":
        return f"({k}Tafsir al-Mukhtasar, {d['ref']})"
    if sorte == "explication_fr":
        return f"({k}Explication HadeethEnc, {d['ref']})"
    if d.get("type") == "coran":
        return f"({k}{d['ref']}" + (", traduction de Muhammad Hamidullah)" if avec_traduction else ")")
    r = f"({k}{d['ref']} — degré : {degre_court(d)}"
    if d.get("grade_class") in FAIBLES or d.get("grade_class") == "inconnu":
        r += f" ; {d.get('grade', '')}"
    return r + ")"


def assembler(lignes, c):
    """C10 : chaque citation est suivie de sa référence exacte, écrite d'après le corpus.
    Les références rédigées par le modèle sont retirées ; un verset cité seulement en arabe reçoit sa traduction."""
    sortie, groupe = [], None   # groupe = [i, sorte, [lignes], champs]

    def vider():
        if not groupe:
            return
        i, sorte, qs, champs = groupe
        d = c.ps[i]
        cles = [fort(q[1:]) for q in qs]
        garde = [q for j, q in enumerate(qs)
                 if not any(k != j and cles[j] and cles[j] in cles[k] and (len(cles[k]) > len(cles[j]) or k < j)
                            for k in range(len(qs)))]
        if len(garde) < len(qs):
            c.journal.append("doublon interne retiré")
            qs[:] = garde
        if d.get("type") == "coran" and sorte == "texte" and "text_fr" not in champs and d.get("text_fr"):
            qs.append("> " + d["text_fr"])
            champs.add("text_fr")
        sortie.extend(qs)
        sortie.append(reference(c, i, sorte if sorte != "texte" else None, "text_fr" in champs))
        sortie.append("")
        # C11 : question sur le sens -> explication des savants, citée telle quelle
        if c.veut_sens and sorte == "texte" and i not in c.explique:
            champ = "tafsir_fr" if d.get("type") == "coran" else "explication_fr"
            if d.get(champ):
                c.explique.add(i)
                sortie.append("> " + d[champ].strip())
                sortie.append(reference(c, i, champ, False))
                sortie.append("")
                c.journal.append("C11 explication des savants ajoutée")

    for l in lignes:
        if l is None:
            continue
        if l.startswith(TAG):
            _, cle, txt = l.split(TAG)
            i, champ = cle.split("|")
            i = int(i)
            sorte = champ if champ in ("tafsir_fr", "explication_fr") else "texte"
            # citation arrêtée en pleine phrase alors que la source continue : on le signale par […]
            src = fort(c.ps[i].get(champ, ""))
            if not re.search(r"[.!?»”\"')\]…]\s*$", txt) and src and not src.endswith(fort(txt)[-40:]):
                txt = txt.rstrip(" ,;:") + " […]"
                c.journal.append("citation tronquée signalée […]")
            if groupe and groupe[0] == i and groupe[1] == sorte:
                groupe[2].append("> " + txt)
                groupe[3].add(champ)
            else:
                vider()
                groupe = [i, sorte, ["> " + txt], {champ}]
            continue
        t = l.strip()
        if re.match(r"^\(.*\)$", t) or re.match(r"^(traduction|selon le tafsir|explication)\b[^.]{0,60}:?$", t, re.I):
            c.journal.append("référence du modèle remplacée") if re.match(r"^\(.*\)$", t) else None
            continue
        if not t and groupe:
            continue
        vider()
        groupe = None
        sortie.append(l)
    vider()
    return "\n".join(sortie)


BASE = ("le Coran (traduction Hamidullah), Sahih al-Bukhari, Sahih Muslim, les Sunan d'Abu Dawud, d'an-Nasa'i et d'Ibn Majah, "
        "le Muwatta de l'imam Malik, les 40 hadiths d'an-Nawawi, 40 hadiths qudsi et les fiches HadeethEnc")
INTROUVABLE = ("Je n'ai retrouvé ce texte (« {q} ») dans aucun des recueils de ma base : {base}. "
               "Cela ne prouve pas à lui seul qu'il est inventé, mais je ne peux pas le présenter comme une parole authentique. "
               "Pour son statut exact, consulte un spécialiste du hadith.")


def controler_texte(texte, passages, question="", strict=True):
    # C15 : question d'authenticité sur un texte cité entre guillemets → l'application répond elle-même
    if AUTHENTICITE.search(question or ""):
        cites_q = [next(g for g in m.groups() if g) for m in
                   re.finditer(r"«\s*([^»]{15,}?)\s*»|“([^”]{15,}?)”|\"([^\"]{15,}?)\"", question)]
        if cites_q:
            c0 = Controle(passages, question, strict)
            trouves = [c0.retrouver(q)[1] for q in cites_q if c0.retrouver(q)[0] in ("exact", "corrige")]
            if trouves:
                passages = [({**d, "impose": True} if k in trouves else d) for k, d in enumerate(passages)]
            else:
                msg = INTROUVABLE.format(q=cites_q[0].strip(" .…"), base=BASE) + "\n\nEt Allah sait mieux."
                return msg, ["C15 texte cité dans la question introuvable dans le corpus (réponse de l'application)"]
    c = Controle(passages, question, strict)
    lignes = []
    for l in texte.split("\n"):
        r = c.ligne(l)
        if r is not None:
            lignes.extend(r.split("\n"))
    corps = assembler(lignes, c)
    # C14 : sujet sensible connu → ses textes de référence authentiques sont toujours montrés, mot pour mot
    manquants = [i for i, d in enumerate(c.ps) if d.get("impose") and i not in c.cites]
    if manquants:
        bloc = []
        for i in manquants:
            d = c.ps[i]
            c.cites.add(i)
            if d.get("type") == "coran" and d.get("text_ar"):
                bloc.append(etiquette(i, "text_ar", d["text_ar"]))
            bloc.append(etiquette(i, "text_fr", d["text_fr"]))
            bloc.append("")
        tete = re.sub(r"\s*et allah sait mieux\.?\s*$", "", corps.strip(), flags=re.I).strip()
        corps = ((tete + "\n\n") if tete else "") + INTRO_REFERENCE + "\n\n" + assembler(bloc, c)
        c.journal.append(f"C14 {len(manquants)} texte(s) de référence du sujet ajouté(s)")
    # C12 : le modèle n'a rien cité alors qu'un passage authentique est jugé très pertinent par le reclasseur
    # → l'application l'ajoute elle-même, mot pour mot, À LA SUITE des phrases d'honnêteté (jamais à leur place).
    # Jamais pour une question d'authenticité (elle porte sur un texte précis) ni pour une question sensible.
    proches = [i for i, d in enumerate(c.ps) if d.get("pertinence", 0) >= PROCHE and d.get("grade_class") not in FAIBLES][:2]
    if not c.cites and proches and not SENSIBLE.search(question) and not AUTHENTICITE.search(question):
        bloc = []
        for i in proches:
            d = c.ps[i]
            c.cites.add(i)
            if d.get("type") == "coran" and d.get("text_ar"):
                bloc.append(etiquette(i, "text_ar", d["text_ar"]))
            bloc.append(etiquette(i, "text_fr", d["text_fr"]))
            bloc.append("")
        garde = re.sub(r"\n*et allah sait mieux\.?\s*$", "", corps.strip(), flags=re.I).strip()
        corps = ((garde + "\n\n") if garde and not c.fiqh else "") + INTRO_PROCHE + "\n\n" + assembler(bloc, c)
        c.journal.append("C12 aucune citation du modèle : texte le plus pertinent ajouté par l'application")
        if not c.fiqh:
            corps += "\n\nEt Allah sait mieux."
            final = c.ouverture() + corps + c.conclusion(corps)
            return re.sub(r"\n\s*\n\s*\n+", "\n\n", final).strip(), c.journal
        corps = assembler(bloc, c)
    if c.fiqh:
        corps = re.sub(r"\n{3,}", "\n\n", corps).strip()
    else:
        corps = relire(corps, c, question)
        corps = re.sub(r"\n{3,}", "\n\n", corps).strip()
        if c.strict and c.cites and not re.match(r"^(voici|>|textes de r)", corps, flags=re.I):
            corps = INTRO_STRICTE + "\n\n" + corps
        if not re.sub(r"et allah sait mieux\.?", "", corps, flags=re.I).strip():
            corps = REPLI + "\n\nEt Allah sait mieux."
            c.journal.append("réponse vide : phrase de repli")
        if not c.cites and not re.search(r"\bsources?\b|hadith|verset", corps, flags=re.I):
            corps = REPLI + "\n\nEt Allah sait mieux."
            c.journal.append("réponse sans citation ni constat : phrase de repli")
    if c.fiqh:
        final = c.ouverture() + corps + c.conclusion(corps)
    else:  # avertissements (C6) puis formule de clôture, toujours présente et toujours en dernier
        corps = re.sub(r"\s*et allah sait mieux\.?\s*$", "", corps, flags=re.I)
        final = c.ouverture() + corps + c.conclusion(corps) + "\n\nEt Allah sait mieux."
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", final).strip(), c.journal


class Flux:
    """Contrôle au fil de l'eau, ligne par ligne (une ligne n'est envoyée qu'une fois vérifiée)."""

    def __init__(self, passages, question=""):
        self.c, self.cur, self.tout = Controle(passages, question), "", ""
        self.ouvert, self.vide = False, True

    @property
    def journal(self):
        return self.c.journal

    def pousser(self, t):
        self.cur += t
        out = []
        if not self.ouvert:
            self.ouvert = True
            out.append(self.c.ouverture())
        while "\n" in self.cur:
            l, self.cur = self.cur.split("\n", 1)
            r = self.c.ligne(l)
            if r is None or (self.c.fiqh and r == "" and self.vide):
                continue
            self.vide = (r == "")
            out.append(r + "\n")
        r = "".join(out)
        self.tout += r
        return r

    def finir(self):
        r = (self.c.ligne(self.cur) or "") if self.cur else ""
        self.cur = ""
        self.tout += r
        return r + self.c.conclusion(self.tout)
