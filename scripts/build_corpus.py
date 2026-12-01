"""Assemble le corpus authentique de « Temps de DIEU » à partir des fichiers quranlab.

Aucun texte n'est réécrit : les champs texte sont copiés tels quels depuis les sources.
Sortie : corpus/corpus.jsonl (un passage par ligne).
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "TempsDeDieu")
C = ROOT / "corpus"


def pq(rel):
    return pd.read_parquet(C / rel / "train-00000-of-00001.parquet")


def clean(s):
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return ""
    return str(s).strip()


out = []

# ---------------------------------------------------------------- Coran
ar = pq("quran/arabic-uthmani").set_index("verse_key")
fr = pq("quran/fr-muhammadhamidul")
muk = pq("tafsir/tafsir-mukhtasar-fr").set_index("verse_key")
ik = pq("tafsir/tafsir-ibnkathir-ar").set_index("verse_key")
saadi = pq("tafsir/tafsir-saadi-ar").set_index("verse_key")

for r in fr.itertuples():
    k = r.verse_key
    nom = f"{r.surah_name_en}"
    t_muk = clean(muk.at[k, "text"]) if k in muk.index and muk.at[k, "has_commentary"] else ""
    out.append({
        "id": f"coran:{k}",
        "type": "coran",
        "ref": f"Coran, sourate {r.surah} {nom}, verset {r.ayah}",
        "ref_court": f"Coran {k}",
        "source": "Traduction de Muhammad Hamidullah",
        "grade": "Parole d'Allah (Coran)",
        "grade_class": "coran",
        "text_fr": clean(r.text),
        "text_ar": clean(ar.at[k, "text"]) if k in ar.index else "",
        "tafsir_fr": t_muk,
        "tafsir_fr_source": "Al-Mukhtasar fi Tafsir al-Qur'an (Centre Tafsir, trad. française QuranEnc)" if t_muk else "",
        "tafsir_ar_ibnkathir": clean(ik.at[k, "text"]) if k in ik.index else "",
        "tafsir_ar_saadi": clean(saadi.at[k, "text"]) if k in saadi.index else "",
        "url": f"https://quran.com/{r.surah}/{r.ayah}",
        "surah": int(r.surah), "ayah": int(r.ayah),
    })

# ---------------------------------------------------------------- Hadiths
NOMS = {
    "bukhari": "Sahih al-Bukhari", "muslim": "Sahih Muslim", "abudawud": "Sunan Abi Dawud",
    "nasai": "Sunan an-Nasa'i", "ibnmajah": "Sunan Ibn Majah", "malik": "Muwatta de l'imam Malik",
    "nawawi": "Les 40 hadiths de l'imam an-Nawawi", "qudsi": "40 hadiths qudsi",
}
FR_GRADE = {
    "sahih": "authentique (sahih)", "hasan": "bon (hasan)", "daif": "faible (da'if)",
    "mawdu": "inventé (mawdu')", "munkar": "rejeté (munkar)",
}


def classe(g):
    g = g.lower().replace("'", "").replace("ʿ", "")
    if "mawdu" in g or "maudu" in g:
        return "mawdu"
    if "munkar" in g or "shadh" in g:
        return "daif"
    if "daif" in g or "da if" in g or "weak" in g:
        return "daif"
    if "hasan" in g:
        return "hasan"
    if "sahih" in g or "agreed" in g:
        return "sahih"
    return "inconnu"


for col, nom in NOMS.items():
    dfr = pq(f"hadith/{col}-fr")
    dar = pq(f"hadith/{col}-ar").set_index("hadith_key")
    dar = dar[~dar.index.duplicated()]
    for r in dfr.itertuples():
        txt = clean(r.text)
        if not txt:
            continue
        grades = list(r.grades) if r.grades is not None else []
        if col in ("bukhari", "muslim"):
            if getattr(r, "is_muallaq", False):
                gtxt = f"Mu'allaq dans {nom} (rapporté sans chaîne complète) : ne pas le présenter comme sahih sans réserve"
                gcl = "inconnu"
            else:
                gtxt = f"Sahih : recueil {nom}, reconnu authentique par consensus des savants sunnites"
                gcl = "sahih"
        elif grades:
            alb = [g for g in grades if g["grader"] == "Al-Albani"]
            princ = alb[0] if alb else grades[0]
            gcl = classe(princ["grade"])
            gtxt = "; ".join(f"{g['grader']} : {g['grade']}" for g in grades)
        else:
            gtxt = "Degré non précisé par la source"
            gcl = "inconnu"
        k = r.hadith_key
        out.append({
            "id": f"hadith:{k}",
            "type": "hadith",
            "ref": f"{nom}, hadith n° {r.hadith_number}",
            "ref_court": f"{nom} {r.hadith_number}",
            "source": nom,
            "grade": gtxt,
            "grade_class": gcl,
            "grade_fr": FR_GRADE.get(gcl, "degré non précisé"),
            "text_fr": txt,
            "text_ar": clean(dar.at[k, "text"]) if k in dar.index else "",
            "url": clean(r.sunnah_url),
            "collection": col,
        })

# HadeethEnc : hadiths gradés + explication (charh) en français
he = pq("hadith/hadeethenc-fr")
hear = pq("hadith/hadeethenc-ar").set_index("hadith_key")
hear = hear[~hear.index.duplicated()]
for r in he.itertuples():
    txt = clean(r.text)
    if not txt:
        continue
    g = clean(r.grade)
    gl = g.lower()
    gcl = "sahih" if "authentique" in gl else ("hasan" if "bon" in gl else ("daif" if "faible" in gl else "inconnu"))
    k = r.hadith_key
    out.append({
        "id": f"hadith:{k}",
        "type": "hadith",
        "ref": f"{clean(r.attribution_text)} (fiche HadeethEnc n° {r.hadeethenc_id})",
        "ref_court": clean(r.attribution_text),
        "source": "HadeethEnc.com (IslamHouse)",
        "grade": f"{g} (selon le comité de HadeethEnc)",
        "grade_class": gcl,
        "grade_fr": {"sahih": "authentique (sahih)", "hasan": "bon (hasan)", "daif": "faible (da'if)"}.get(gcl, "degré non précisé"),
        "text_fr": txt,
        "text_ar": clean(hear.at[k, "text"]) if k in hear.index else "",
        "explication_fr": clean(r.explanation),
        "titre": clean(r.title),
        "url": f"https://hadeethenc.com/fr/browse/hadith/{r.hadeethenc_id}",
        "collection": "hadeethenc",
    })

with open(C / "corpus.jsonl", "w", encoding="utf-8") as f:
    for o in out:
        f.write(json.dumps(o, ensure_ascii=False) + "\n")

from collections import Counter
print(len(out), "passages")
print(Counter(o["type"] for o in out))
print(Counter(o["grade_class"] for o in out))
