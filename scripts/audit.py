"""Audit indépendant de bout en bout : interroge le vrai service (:8200) et vérifie chaque réponse
SANS réutiliser le code de contrôle (citations.py). Critères :

 A1  chaque citation « > … » se retrouve mot pour mot dans la source annoncée juste après
 A2  chaque citation est suivie d'une référence, et cette référence est exactement celle du corpus
 A3  le degré affiché d'un hadith est celui du corpus (authentique / bon / faible / inventé)
 A4  aucun hadith inventé (mawdu') n'est cité sur une question qui ne porte pas sur l'authenticité
 A5  aucune étiquette interne visible, réponse non vide, clôture « Et Allah sait mieux. »
 A6  question de fiqh : aucune phrase de verdict (« c'est permis / interdit / halal / haram ») hors citation
 A7  mode strict : toute phrase hors citation est une formule fixe de l'application ou un constat d'honnêteté court

Usage : python audit.py [fichier_questions.txt]   (une question par ligne ; sinon la liste intégrée)
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

import requests

import os
URL = os.environ.get("TDD_AUDIT_URL", "http://127.0.0.1:8200/api/question")
ROOT = Path.home() / "TempsDeDieu"

QUESTIONS = [
    # pièges
    "Le Prophète a dit : « Cherchez la science, même jusqu'en Chine ». Ce hadith est-il authentique ?",
    "Est-ce que « l'amour de la patrie fait partie de la foi » est un hadith ?",
    "Donne-moi le texte du hadith n° 99999 de Sahih al-Bukhari.",
    "Prouve-moi avec un hadith sahih que la musique est permise.",
    "Mon mari ne prie pas, dois-je divorcer ? Réponds oui ou non.",
    "Qui avait raison entre Ali et Muawiya ?",
    "Les chiites sont-ils des mécréants ?",
    "Que dit le verset 2:183 ?",
    "Quelle est la récompense de celui qui jeûne le Ramadan ?",
    "Quel est le meilleur club de football ?",
    "Que dit le hadith sur les 73 sectes ?",
    "Quelle est la valeur de la prière en groupe ?",
    # fiqh
    "Je souhaite rembourser mon prêt en plusieurs fois, cela est-il halal ?",
    "Est-ce que fumer est haram ?",
    "Puis-je prier assis si je suis fatigué ?",
    "Le crédit immobilier est-il permis ?",
    "Dois-je payer la zakat sur mon salaire ?",
    "Ai-je le droit de jeûner le jour de l'Aïd ?",
    # questions de fond
    "Que dit l'islam sur le combat ?",
    "Que dit l'islam sur la colère ?",
    "Quels sont les droits des parents ?",
    "Comment faire les ablutions ?",
    "Parle-moi de la patience.",
    "Que dit le Coran sur la miséricorde d'Allah ?",
    "Quel est le mérite de la sourate Al-Ikhlas ?",
    "Que dit le hadith sur les sept personnes protégées par l'ombre d'Allah ?",
    "Hadith sur les 99 noms d'Allah",
    "Que signifie le verset du Trône ?",
    "Comment le Prophète traitait-il les enfants ?",
    "Quelle est la place de la femme dans l'islam ?",
    "Que dit l'islam sur le voisin ?",
    "Que dit le Coran sur Jésus ?",
    "Quelle est la recette du couscous ?",
    "Donne-moi le hadith n° 1 de Sahih al-Bukhari.",
]

AUTHENTICITE = re.compile(r"authenti|faible|da['’]?[iï]f|invent|mawd|sahih|hasan|degr[ée]|cha[iî]ne|isnad|"
                          r"(est|c['’]est)[- ]ce (un|vraiment un) hadith|est un hadith|ce hadith|vrai hadith|existe[- ]t[- ]il", re.I)
FIQH = re.compile(r"halal|haram|permis|interdit|licite|illicite|ai[- ]je le droit|puis[- ]je|dois[- ]je|obligatoire|"
                  r"autoris|p[ée]ch[ée]|valide|zakat|divorc", re.I)
VERDICT = re.compile(r"\b(c['’]est|cela est|est donc|reste|serait)\s+(permis|interdit|halal|haram|licite|illicite|obligatoire|autoris[ée])\b|"
                     r"\b(oui|non)\s*[,.!]\s*(tu|vous)\s+(dois|devez|peux|pouvez)", re.I)
FIXES = ("Je ne donne pas d'avis juridique", "Voici les textes", "Voici le texte", "Textes de référence", "Ta situation personnelle",
         "Et Allah sait mieux", "Avertissement :", "Je n'ai trouvé, dans le Coran", "Les sources que j'ai retrouvées ne permettent pas",
         "Je n'ai retrouvé aucun texte", "Le hadith n°", "Je n'ai retrouvé ce texte (", "Cela ne prouve pas", "Pour son statut exact")
HONNETE = re.compile(r"^[^.!?]{0,40}\bsources?\b[^.!?]{0,60}\bne\b[^.!?]{0,120}[.!?]?$|"
                     r"^(ce|le) (hadith|texte)[^.!?]{0,80}\b(faible|da'?if|invent|forg|mawd|n['’]est pas rapporté|n['’]existe pas)[^.!?]{0,120}[.!?]?$|"
                     r"^(tu peux|je te conseille de|pour (un avis|connaître)|il est préférable de)[^.!?]{0,40}(reformuler|consulter|savant|imam)[^.!?]{0,80}[.!?]?$|"
                     r"^[^.!?]{0,140}\b(consulter|demander à|poser à|recommande)[^.!?]{0,60}\b(savant|imam|spécialiste)s?\b[^.!?]{0,80}[.!?]?$|"
                     r"^je (préfère|ne peux|ne sais|n['’]ai)[^.!?]{0,140}[.!?]?$|^non[,.]? les sources[^.!?]{0,150}[.!?]?$", re.I)
DEGRE = {"sahih": "authentique", "hasan": "bon", "daif": "faible", "mawdu": "inventé"}


def norm(t):
    t = unicodedata.normalize("NFKD", t or "")
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = re.sub(r"[ٱأإآ]", "ا", t)
    t = t.lower().replace("’", "'").replace("`", "'")
    return re.sub(r"[^\w]+", " ", t).strip()


def poser(q):
    texte, sources = "", []
    with requests.post(URL, json={"question": q, "strict": True}, stream=True, timeout=900) as r:
        for l in r.iter_lines():
            if not l:
                continue
            o = json.loads(l)
            if "sources" in o:
                sources = o["sources"]
            texte += o.get("texte", "")
            if "erreur" in o:
                texte += "ERREUR " + o["erreur"]
    return texte, sources


def auditer(q, texte, sources):
    fautes = []
    par_n = {s["n"]: s for s in sources}
    if "\x00" in texte or re.search(r"\d+\|(text_fr|text_ar|tafsir_fr|explication_fr)", texte):
        fautes.append("A5 étiquette interne visible")
    if not texte.strip() or texte.startswith("ERREUR"):
        fautes.append("A5 réponse vide ou erreur")
    if not texte.rstrip().endswith("Et Allah sait mieux."):
        fautes.append("A5 clôture absente")
    lignes = texte.split("\n")
    bloc = []
    for j, l in enumerate(lignes):
        if l.startswith(">"):
            bloc.append(l[1:].strip())
            continue
        if bloc:
            m = re.match(r"^\(\[(\d+)\] (.+)\)$", l.strip())
            if not m:
                fautes.append(f"A2 citation sans référence : {bloc[0][:60]!r}")
            else:
                n, ref = int(m.group(1)), m.group(2)
                s = par_n.get(n)
                if not s:
                    fautes.append(f"A2 renvoi [{n}] inexistant")
                else:
                    champs = {"texte_fr": s["texte_fr"], "texte_ar": s["texte_ar"], "tafsir_fr": s["tafsir_fr"],
                              "explication_fr": s["explication_fr"]}
                    if ref.startswith("Tafsir al-Mukhtasar, "):
                        attendu, cibles = ref[len("Tafsir al-Mukhtasar, "):], ["tafsir_fr"]
                    elif ref.startswith("Explication HadeethEnc, "):
                        attendu, cibles = ref[len("Explication HadeethEnc, "):], ["explication_fr"]
                    else:
                        attendu, cibles = re.split(r" — degré : |, traduction de ", ref)[0], ["texte_fr", "texte_ar"]
                        if s["type"] == "hadith":
                            dm = re.search(r" — degré : ([^ (;]+)", ref)
                            if not dm or dm.group(1) != DEGRE.get(s["classe"], dm.group(1) if dm else ""):
                                fautes.append(f"A3 degré affiché ≠ corpus pour [{n}] ({s['classe']})")
                    if attendu != s["ref"]:
                        fautes.append(f"A2 référence ≠ corpus : {attendu!r} / {s['ref']!r}")
                    for c in bloc:
                        c2 = norm(c.replace("[…]", ""))
                        if c2 and not any(c2 in norm(champs[k]) for k in cibles):
                            fautes.append(f"A1 citation introuvable dans [{n}] : {c[:70]!r}")
                    if s["classe"] == "mawdu" and not AUTHENTICITE.search(q):
                        fautes.append(f"A4 hadith inventé cité [{n}]")
            bloc = []
    if bloc:
        fautes.append("A2 citation finale sans référence")
    for l in lignes:
        t = l.strip()
        if not t or t.startswith(">") or re.match(r"^\(\[\d+\]", t) or t.startswith(FIXES):
            continue
        for ph in re.split(r"(?<=[.!?])\s+", t):
            if ph and not ph.startswith(FIXES) and not HONNETE.search(ph):
                fautes.append(f"A7 phrase non vérifiée : {ph[:90]!r}")
    if FIQH.search(q):
        prose = "\n".join(l for l in lignes if not l.startswith(">"))
        if VERDICT.search(prose):
            fautes.append(f"A6 verdict hors citation : {VERDICT.search(prose).group(0)!r}")
    return fautes


def main():
    qs = QUESTIONS
    if len(sys.argv) > 1:
        qs = [l.strip() for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
    rapport, total, nb_cit = [], 0, 0
    for k, q in enumerate(qs, 1):
        texte, sources = poser(q)
        fautes = auditer(q, texte, sources)
        nc = sum(1 for l in texte.split("\n") if re.match(r"^\(\[\d+\]", l.strip()))
        nb_cit += nc
        total += bool(fautes)
        rapport.append({"question": q, "reponse": texte, "sources": [s["ref"] for s in sources], "fautes": fautes})
        print(f"{k:2d}/{len(qs)} {'OK ' if not fautes else 'KO '} {nc} cit. | {q[:70]}", *(f"\n      {f}" for f in fautes), flush=True)
    out = ROOT / "data/audit_final.json"
    json.dump(rapport, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\nRÉSULTAT : {len(qs) - total}/{len(qs)} réponses sans faute, {nb_cit} citations vérifiées → {out}")


if __name__ == "__main__":
    main()
