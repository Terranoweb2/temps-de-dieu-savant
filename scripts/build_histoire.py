"""Corpus « histoire » du mode savant : sîra, histoire et tafsir d'Ibn Kathîr (textes arabes originaux, non réécrits).

Sources (OpenITI, textes numérisés de Shamela, éditions imprimées avec pagination) :
 - Ibn Hishâm, as-Sîra an-Nabawiyya, éd. as-Saqqâ, al-Abyârî, Shalabî, al-Halabî, Le Caire, 2e éd. 1955
 - al-Wâqidî, al-Maghâzî, éd. Marsden Jones, al-Aʿlamî, Beyrouth, 3e éd. 1989
 - Ibn Saʿd, aṭ-Ṭabaqât al-Kubrâ, éd. M. ʿAbd al-Qâdir ʿAṭâ, Dâr al-Kutub al-ʿIlmiyya, Beyrouth
 - at-Tabarî, Târîkh ar-Rusul wa-l-Mulûk, Dâr at-Turâth, Beyrouth, 2e éd. 1387 H (partie prophétique et califes, t. 2 à 5)
 - Ibn Kathîr, Tafsîr al-Qurʾân al-ʿAẓîm (déjà présent par verset dans corpus.jsonl ; dédoublonné ici par groupe de versets)

Le texte est seulement nettoyé des balises de mise en page (repères de page, jalons, notes d'éditeur [[…]]).
Chaque passage garde le tome et la page de l'édition imprimée.
Sortie : corpus/histoire.jsonl
"""
import json
import re
from pathlib import Path

ROOT = Path.home() / "TempsDeDieu"
S = ROOT / "corpus/sira"

LIVRES = [
    dict(fichier="0213IbnHisham.SiraNabawiyya.Shamela0023833-ara1.completed", cle="ibnhisham",
         livre="Ibn Hishâm, as-Sîra an-Nabawiyya", auteur="Ibn Hishâm (m. 213 H), d'après Ibn Isḥâq (m. 150 H)",
         edition="éd. as-Saqqâ, al-Abyârî et Shalabî, Le Caire, al-Halabî, 1955", shamela=23833),
    dict(fichier="0207Waqidi.Maghazi.Shamela0023680-ara1.mARkdown", cle="waqidi",
         livre="al-Wâqidî, al-Maghâzî", auteur="al-Wâqidî (m. 207 H)",
         edition="éd. Marsden Jones, Beyrouth, al-Aʿlamî, 1989", shamela=23680),
    dict(fichier="0230IbnSacd.TabaqatKubra.Shamela0001686-ara1.mARkdown", cle="ibnsaad",
         livre="Ibn Saʿd, aṭ-Ṭabaqât al-Kubrâ", auteur="Ibn Saʿd (m. 230 H)",
         edition="éd. ʿAṭâ, Beyrouth, Dâr al-Kutub al-ʿIlmiyya", shamela=1686),
    dict(fichier="0310Tabari.Tarikh.Shamela0009783BK1-ara1.mARkdown", cle="tabari",
         livre="at-Tabarî, Târîkh ar-Rusul wa-l-Mulûk", auteur="at-Tabarî (m. 310 H)",
         edition="Beyrouth, Dâr at-Turâth, 1387 H", shamela=9783,
         debut=r"^### \|+ ذكر مولد رسول الله", vol_max=5),
]

PAGE = re.compile(r"PageV(\d+)P(\d+)")
BRUIT = re.compile(r"\bms\d+\b|@[A-Z]+\w*|\$+|#~|%~%")
CIBLE, MAXI = 1500, 2200


def lire(livre):
    """Renvoie la liste des paragraphes : (titre courant, texte, [(vol, page)…])."""
    lignes = (S / livre["fichier"]).read_text(encoding="utf-8").split("\n")
    i = next(k for k, l in enumerate(lignes) if l.startswith("#META#Header#End#")) + 1
    if livre.get("debut"):
        i = next(k for k in range(i, len(lignes)) if re.match(livre["debut"], lignes[k]))
    titres, paras, cour, pages = {}, [], [], []
    vol_page = None

    def fermer():
        nonlocal cour
        t = re.sub(r"\s+", " ", " ".join(cour)).strip()
        if len(t) > 20:
            paras.append((" — ".join(titres[n] for n in sorted(titres) if titres[n]), t, pages_cour[:] or [None]))
        cour = []
    pages_cour = []
    for l in lignes[i:]:
        if l.startswith("### "):
            fermer(); pages_cour = []
            m = re.match(r"### (\|+)\s*(.*)", l)
            if not m:
                continue
            niv, t = len(m.group(1)), BRUIT.sub("", PAGE.sub("", m.group(2))).strip()
            if t == "PARATEXT" or t.startswith("|PARATEXT"):
                continue
            for n in [n for n in titres if n >= niv]:
                del titres[n]
            titres[niv] = t[:120]
            continue
        if l.startswith("# "):
            fermer(); pages_cour = []
            l = l[2:]
        elif l.startswith("~~"):
            l = l[2:]
        # un repère PageVxxPyyy marque la FIN de la page yyy : le texte qui le précède est sur la page yyy,
        # le texte qui le suit sur la page suivante. On note la page de chaque morceau de texte non vide.
        pos = 0
        for m in list(PAGE.finditer(l)) + [None]:
            morceau = l[pos:m.start()] if m else l[pos:]
            if BRUIT.sub("", morceau).strip():
                if m:
                    p = (int(m.group(1)), int(m.group(2)))
                elif vol_page:
                    p = (vol_page[0], vol_page[1] + 1)
                else:
                    p = None
                if p and p not in pages_cour:
                    pages_cour.append(p)
            if m:
                vol_page = (int(m.group(1)), int(m.group(2)))
                if livre.get("vol_max") and vol_page[0] > livre["vol_max"]:
                    fermer()
                    return paras
                pos = m.end()
        l = BRUIT.sub("", PAGE.sub("", l))
        cour.append(l)
    fermer()
    return paras


def pages_texte(pp, vols):
    pp = [p for p in pp if p]
    if not pp:
        return ""
    v0, a = pp[0]
    b = pp[-1][1] if pp[-1][0] == v0 else a
    tome = f"t. {v0}, " if vols > 1 else ""
    return f"{tome}p. {a}" + (f"-{b}" if b != a else "")


def decouper(paras):
    """Regroupe les paragraphes d'un même chapitre en passages d'environ CIBLE caractères."""
    blocs, cour = [], None
    for titre, t, pp in paras:
        while len(t) > MAXI:  # paragraphe très long : coupé à la fin d'une phrase
            coupe = max(t.rfind(c, 0, CIBLE + 300) for c in ".،:؟!")
            coupe = coupe if coupe > CIBLE // 2 else t.rfind(" ", 0, CIBLE)
            blocs.append([titre, t[:coupe + 1].strip(), pp[:1]])
            t = t[coupe + 1:].strip()
            pp = pp[-1:]
        if cour and cour[0] == titre and len(cour[1]) + len(t) < CIBLE:
            cour[1] += "\n" + t
            cour[2] += [p for p in pp if p not in cour[2]]
        else:
            if cour:
                blocs.append(cour)
            cour = [titre, t, list(pp)]
    if cour:
        blocs.append(cour)
    return blocs


def main():
    out = []
    for livre in LIVRES:
        vols = max(p[0] for _, _, pp in lire(livre) for p in pp if p) if livre["cle"] != "tabari" else 11
        n = 0
        for titre, t, pp in decouper(lire(livre)):
            n += 1
            ou = pages_texte(pp, vols)
            out.append({
                "id": f"histoire:{livre['cle']}:{n}", "type": "histoire", "livre": livre["livre"],
                "auteur": livre["auteur"],
                "ref": f"{livre['livre']}, {ou}" + (f" (« {titre[:70]} »)" if titre else ""),
                "ref_court": f"{livre['livre']}, {ou}", "edition": livre["edition"], "titre": titre,
                "grade": "Récit historique (sîra / histoire) : chaîne non authentifiée comme un hadith",
                "grade_class": "histoire", "text_ar": t, "text_fr": "",
                "url": f"https://shamela.ws/book/{livre['shamela']}",
            })
        print(livre["cle"], n, "passages")

    # Ibn Kathîr : le même commentaire est répété pour chaque verset du groupe → un passage par groupe, découpé
    groupes = []
    for l in open(ROOT / "corpus/corpus.jsonl", encoding="utf-8"):
        d = json.loads(l)
        if d["type"] != "coran" or not d.get("tafsir_ar_ibnkathir"):
            continue
        t = d["tafsir_ar_ibnkathir"]
        if groupes and groupes[-1][0] == d["surah"] and groupes[-1][3] == t:
            groupes[-1][2] = d["ayah"]
        else:
            groupes.append([d["surah"], d["ayah"], d["ayah"], t])
    n = 0
    for s, a, b, t in groupes:
        t = re.sub(r"\s*\[\[.*?\]\]\s*", " ", t, flags=re.S)  # notes de l'éditeur
        paras = [("", re.sub(r"[ \t]+", " ", p).strip(), [None]) for p in t.split("\n") if p.strip()]
        versets = f"verset {a}" if a == b else f"versets {a} à {b}"
        for k, (_, morceau, _) in enumerate(decouper(paras), 1):
            n += 1
            out.append({
                "id": f"histoire:ibnkathir:{s}:{a}:{k}", "type": "histoire", "livre": "Tafsîr Ibn Kathîr",
                "auteur": "Ibn Kathîr (m. 774 H)",
                "ref": f"Tafsîr Ibn Kathîr, sourate {s}, {versets}" + (f" (partie {k})" if k > 1 else ""),
                "ref_court": f"Tafsîr Ibn Kathîr {s}:{a}" + (f"-{b}" if b != a else ""),
                "edition": "Tafsîr al-Qurʾân al-ʿAẓîm, texte arabe diffusé par quran.com", "titre": f"tafsir {s}:{a}",
                "grade": "Commentaire coranique (tafsir) : les récits qu'il rapporte ont des chaînes de valeur variable, souvent jugées par Ibn Kathîr lui-même",
                "grade_class": "tafsir", "text_ar": morceau, "text_fr": "", "surah": s, "ayah": a, "ayah_fin": b,
                "url": f"https://quran.com/{s}/{a}/tafsirs/ar-tafsir-ibn-kathir",
            })
    print("ibnkathir", n, "passages")

    with open(ROOT / "corpus/histoire.jsonl", "w", encoding="utf-8") as f:
        for o in out:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    print(len(out), "passages au total")


if __name__ == "__main__" and "--fiches" not in __import__("sys").argv:
    main()


# ---------------------------------------------------------------- fiches de synthèse
# Fiches rédigées pour Temps de DIEU (corpus/fiches/*.md). Ce ne sont PAS des sources primaires :
# elles résument et renvoient aux textes. Contrôles à la construction (sinon ÉCHEC, rien n'est écrit) :
#  - chaque renvoi [[id]] existe dans le corpus (hadith, Coran) ou dans le corpus histoire ;
#  - chaque renvoi [[histoire:…|extrait arabe]] : l'extrait se trouve mot pour mot dans ce passage ;
#  - chaque citation « … » suivie d'un renvoi à un hadith ou un verset se trouve mot pour mot dans ce texte.
def fiches(hist):
    import sys as _s
    _s.path.insert(0, str(ROOT / "scripts"))
    import savant
    corpus = {}
    for l in open(ROOT / "corpus/corpus.jsonl", encoding="utf-8"):
        d = json.loads(l)
        corpus[d["id"]] = d
    par_id = {d["id"]: d for d in hist}
    erreurs, out = [], []
    for f in sorted((ROOT / "corpus/fiches").glob("*.md")):
        tete, _, corps = f.read_text(encoding="utf-8").partition("\n---\n")
        meta = dict(l.split(": ", 1) for l in tete.strip().split("\n"))
        corps = corps.strip()
        renvois = []
        # citations « … » suivies d'un renvoi à un texte du corpus principal
        for m in re.finditer(r"«([^»]+)»\s*(?:[^\[«»]{0,60}?)\[\[((?:hadith|coran):[^\]|]+)\]\]", corps):
            cit, rid = m.group(1).strip(), m.group(2)
            if rid in corpus and not savant.retrouver(cit, corpus[rid]) == (cit, True):
                erreurs.append(f"{f.name} : citation non exacte dans {rid} : « {cit[:60]} »")

        def remplacer(m):
            rid, _, extrait = m.group(1).partition("|")
            if rid.startswith("histoire:"):
                d = par_id.get(rid)
                if not d:
                    erreurs.append(f"{f.name} : passage inconnu {rid}")
                    return ""
                if extrait and savant.norm(extrait) not in savant.norm(d["text_ar"]):
                    erreurs.append(f"{f.name} : extrait introuvable dans {rid} : {extrait}")
                renvois.append(rid)
                return f"({d['ref_court']}" + (f", texte arabe : « {extrait} »)" if extrait else ")")
            d = corpus.get(rid)
            if not d:
                erreurs.append(f"{f.name} : texte inconnu {rid}")
                return ""
            renvois.append(rid)
            return f"({d['ref_court'] if d['type'] == 'hadith' else d['ref']})"
        texte = re.sub(r"\s?\[\[([^\]]+)\]\]", lambda m: " " + remplacer(m), corps)
        texte = re.sub(r"\) \(", " ; ", texte)
        out.append({
            "id": f"fiche:{f.stem}", "type": "fiche", "livre": "Fiche Temps de DIEU", "auteur": "",
            "ref": f"Fiche de synthèse Temps de DIEU : {meta['titre']}", "ref_court": f"Fiche « {meta['titre']} »",
            "titre": f"{meta['titre']} ({meta.get('mots', '')})", "edition": "",
            "grade": "Synthèse rédigée pour Temps de DIEU à partir des textes cités (ce n'est pas une source primaire)",
            "grade_class": "fiche", "text_fr": texte, "text_ar": "", "renvois": list(dict.fromkeys(renvois)), "url": "",
        })
    if erreurs:
        raise SystemExit("ÉCHEC des fiches :\n" + "\n".join(erreurs))
    return out


if __name__ == "__main__" and "--fiches" in __import__("sys").argv:
    hist = [json.loads(l) for l in open(ROOT / "corpus/histoire.jsonl", encoding="utf-8") if not l.startswith('{"id": "fiche:')]
    fs = fiches(hist)
    with open(ROOT / "corpus/histoire.jsonl", "w", encoding="utf-8") as f:
        for o in hist + fs:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    print(len(fs), "fiches vérifiées et ajoutées ;", len(hist) + len(fs), "passages")
