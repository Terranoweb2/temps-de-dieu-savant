"""Messages de conversation (salutations, remerciements, « ça va », « qui es-tu »…).

Ils ne déclenchent PAS de recherche de hadiths : l'application répond elle-même, de façon naturelle,
avec des formules exactes (réponse au salam, à « jazâk Allâhu khayran », etc.), sans passer par le modèle.
Si le message commence par une salutation suivie d'une vraie question, la salutation est rendue
puis la question est traitée normalement.
"""
import re
import unicodedata

PRESENTATION = ("Je suis Temps de DIEU Savant. Pose-moi ta question sur le Coran, la Sunna ou les tafsirs : "
                "je te réponds uniquement à partir de sources authentiques, avec les textes exacts, leur référence et leur degré d'authenticité.")

QUI = ("Je suis Temps de DIEU Savant, un assistant de recherche dans les sources de l'islam sunnite, "
       "conçu par le Dr TOH Jean Georges Glacia avec VOIE TV.\n\n"
       "Ma priorité est l'authenticité des sources : je ne m'appuie que sur des textes vérifiables. "
       "Ma base contient le Coran (texte arabe et traduction de Muhammad Hamidullah, avec le tafsir al-Mukhtasar), "
       "Sahih al-Bukhari, Sahih Muslim, les Sunan d'Abu Dawud, d'an-Nasa'i et d'Ibn Majah, le Muwatta de l'imam Malik, "
       "les 40 hadiths d'an-Nawawi, 40 hadiths qudsi et les fiches HadeethEnc.\n\n"
       "Chaque texte que je cite est vérifié mot pour mot dans cette base, avec sa référence et son degré "
       "(authentique, bon, faible ou inventé). Je ne donne pas de fatwa : pour un avis sur ta situation, "
       "il faut consulter un savant. Et je ne suis qu'un programme : je peux me tromper sur le choix des textes, "
       "jamais sur leur contenu, que je recopie tel quel.")


def plat(t):
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("’", "'").replace("`", "'").replace("ʿ", "").replace("ʾ", "")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9'؀-ۿ ]+", " ", t)).strip()


# formules (sur texte « plat » : minuscules, sans accents ni ponctuation)
SALAM = r"(as+|es+|a)?[- ]?sal[ae]+m+u?(ou|u)?\s*'?\s*(a|3)?l[ae]+i?[iy]?(kou?m|kum|koum|kom|kon)?(\s+wa\s+ra?h?ma?t\w*(\s+\w+)?(\s+wa\s+bar[ae]ka?t\w*)?)?|salam|slm|السلام عليكم\S*"
PAIX = r"la paix (soit )?(sur|avec) (toi|vous)( (ainsi que|et) (la misericorde|sa misericorde)( d'allah)?( (et|ainsi que) (sa|ses) benedictions?)?)?"
RETOUR_SALAM = r"wa?\s*'?\s*(a|3)?l[ae]i?[iy]?(kou?m|kum|koum)\s*(as+|es+)?[- ]?sal[ae]+m\w*(\s+wa\s+ra?h?ma?t\w*)?(\s+wa\s+bar[ae]ka?t\w*)?|وعليكم السلام\S*"
BONJOUR = r"bonjour|bonsoir|bon matin|salut|coucou|hello|hi|hey|yo|wesh|bjr|bsr|cc|slt|re ?bonjour|rebonjour"
CAVA = r"(comment )?(ca|sa) va( bien)?( et toi| et vous)?|comment (vas[- ]tu|allez[- ]vous|tu vas|ca va)|tu vas bien|vous allez bien|la forme|quoi de neuf"
REPONSE_CAVA = r"(ca va|sa va|tres bien|bien|super|nickel|tranquille|pas mal)( merci)?( et toi)?|(al ?)?ham(m)?d[ou]?u?l+ill?ah?( (et|ca va) toi)?|hamdoulah|hamdulillah"
MERCI = (r"(merci|thanks?|thank you|thx|mrc)(\s+(beaucoup|bien|infiniment|mille fois|encore|a toi|a vous|bcp|pour (ta|cette|la|tes|votre|vos|ton) "
         r"(reponse|reponses|aide|explication|explications|recherche|travail)|pour tout|c'est (gentil|top|clair)))*")
JAZAK = r"(dja|ja)z[ae]+[kh]?(a|i)?\s*(allah|allahu|allahou|ellah|llah)\w*(\s*(khayr|khair|kheir|khayran|khairan)\w*)?"
BARAKA = r"bara?ka?\s*(allah|allahu|allahou|llah|lah|ellah)\w*\s*(fi+|fik|fiki|fikoum|fikum|fiha)?\w*"
AUREVOIR = r"au revoir|a bientot|a plus( tard)?|a\+|bye|bonne (nuit|soiree|journee|fin de journee)|ciao|salut a toi|a demain|fi ama+ni? ?(llah|allah)\w*|qu'allah te (garde|protege)"
QUI_ES_TU = r"(qui|quoi) (es[- ]tu|etes[- ]vous|es tu|tu es)|tu es qui|c'est quoi (cette appli|ce site|temps de dieu)|presente[- ]toi|que (sais[- ]tu|peux[- ]tu) faire|tu (sers|sert) a quoi|comment (tu )?(marches|fonctionnes)( tu)?|t'es qui|qui t'a (cree|fait|concu|developpe|programme|entraine)|qui (est|sont) (ton|tes) (createur|concepteur|auteur)s?|(quel|c'est quoi ton) (modele|ia|intelligence artificielle)|es[- ]tu (chatgpt|gpt|qwen|llama|gemini|claude|une ia)"
OK = r"ok(ay)?|d'accord|dac|daccord|entendu|compris|parfait|super|top|cool|tres bien|genial|oui|non|ah bon|je vois|ah d'accord"
AMIN = r"a+m+[ie]+n+e?"
DHIKR = {
    r"(sou?|su)b(h|7)an[ae] ?(allah|llah)\w*": "Subḥâna-llâh.",
    r"(al ?)?ham(m)?d[ou]?u?l+ill?ah?|hamdoulah|hamdulillah": "Al-ḥamdu li-llâh.",
    r"allah(ou|u)? ?akbar": "Allâhu akbar.",
    r"(in ?ch|in ?sh|inch|insh)a+ ?(allah|llah)": "In châ' Allâh.",
    r"ma ?ch?a+ ?(allah|llah)|machallah|mashallah": "Mâ châ' Allâh, tabâraka-llâh.",
    r"astagh?f[ie]rr?o?u?l+ah|astaghfirullah": "Astaghfiru-llâh. Qu'Allah nous pardonne à tous.",
    r"bi?sm?i?l+ah(i)?( ar ?rahman ar ?rahim)?|bismillah": "Bismi-llâh. Je t'écoute, pose ta question.",
}


def _seul(motif, t):
    return re.fullmatch(rf"(?:{motif})(?:\s+(?:a toi|a vous|mon frere|ma soeur|akhi|ukhti|frere|soeur|tout le monde|"
                        rf"temps de dieu|l'ami|toi))*", t) is not None


def repondre(message, deja_parle=False):
    """Renvoie (reponse_complete, reste) :
       - reponse_complete : texte final si le message n'est QUE de la conversation (sinon None) ;
       - reste : (prefixe, question) si le message commence par une salutation suivie d'une vraie question."""
    t = plat(message)
    if not t:
        return None, None
    suite = "" if deja_parle else "\n\n" + PRESENTATION
    relance = "\n\nQu'est-ce que je peux chercher pour toi ?" if deja_parle else ""

    # --- message entièrement conversationnel
    if _seul(SALAM, t):
        return "Wa ʿalaykum as-salâm wa raḥmatu-llâhi wa barakâtuh." + (suite or relance), None
    if _seul(PAIX, t):
        return "Et sur toi la paix, ainsi que la miséricorde d'Allah et Sa bénédiction." + (suite or relance), None
    if _seul(RETOUR_SALAM, t):
        return "Qu'Allah te bénisse." + (suite or relance), None
    m = re.fullmatch(rf"({BONJOUR})(?:\s+(?:a toi|a vous|tout le monde|temps de dieu|l'ami))?", t)
    if m:
        mot = m.group(1)
        mot = {"bjr": "bonjour", "bsr": "bonsoir", "slt": "salut", "cc": "coucou", "hi": "hello", "hey": "hello",
               "yo": "salut", "wesh": "salut", "rebonjour": "re-bonjour", "re bonjour": "re-bonjour"}.get(mot, mot)
        return mot[:1].upper() + mot[1:] + " !" + (suite or relance), None
    if re.fullmatch(rf"(?:(?:{BONJOUR}|{SALAM})\s+)?(?:{CAVA})", t):
        salam = re.match(SALAM, t) and not re.match(BONJOUR, t)
        debut = "Wa ʿalaykum as-salâm wa raḥmatu-llâh. " if salam else ""
        return (debut + "Al-ḥamdu li-llâh, merci de demander. Je ne suis qu'un programme, donc je n'ai ni fatigue ni humeur, "
                "mais je suis prêt à t'aider. Et toi, comment vas-tu ?"), None
    if _seul(REPONSE_CAVA, t):
        return "Al-ḥamdu li-llâh, tant mieux. Qu'est-ce que je peux chercher pour toi ?", None
    if _seul(JAZAK, t):
        return "Wa iyyâk. Qu'Allah te récompense aussi. N'hésite pas si tu as une autre question.", None
    if _seul(BARAKA, t):
        return "Wa fîk bâraka-llâh. N'hésite pas si tu as une autre question.", None
    if _seul(MERCI, t):
        return "Avec plaisir. N'hésite pas si tu as une autre question.", None
    if _seul(AUREVOIR, t):
        return "Au revoir, qu'Allah te garde. Wa-s-salâmu ʿalaykum.", None
    if re.fullmatch(rf"(?:(?:{BONJOUR}|{SALAM})\s+)?(?:{QUI_ES_TU})(?:\s+(?:et\s+)?(?:{QUI_ES_TU}))*(?:\s+\w+){{0,3}}", t):
        return QUI, None
    if _seul(AMIN, t):
        return "Âmîn.", None
    for motif, rep in DHIKR.items():
        if _seul(motif, t):
            return rep, None
    if _seul(OK, t):
        return "Très bien. Pose-moi ta question quand tu veux.", None

    # --- salutation suivie d'une vraie question : on rend le salut, puis on traite la question
    for motif, rep in ((SALAM, "Wa ʿalaykum as-salâm wa raḥmatu-llâhi wa barakâtuh."), (BONJOUR, None)):
        m = re.match(rf"(?:{motif})\b", t)
        # « Salut est-il un mot arabe ? » n'est pas une salutation : on exige une ponctuation après « salut / bonjour »
        if m and rep is None and not re.match(r"^\s*\S+(\s+(a toi|a vous|tout le monde))?\s*[,!.;:\n]", message.strip()):
            m = None
        if m:
            brut = message.strip()
            # retire la salutation dans le message d'origine (on compte les mots retirés)
            n = len(m.group(0).split())
            mots = brut.split()
            question = " ".join(mots[n:]).lstrip(" ,;:!.-–—")
            question = re.sub(r"^(à toi|a toi|à vous|a vous|tout le monde|mon frère|ma sœur|ma soeur|akhi|ukhti)\s*[,;:!.]?\s*", "",
                              question, flags=re.I)
            if len(plat(question).split()) >= 2:
                if rep is None:
                    rep = mots[0].strip(",;:!.").capitalize() + " !"
                return None, (rep, question)
    return None, None
