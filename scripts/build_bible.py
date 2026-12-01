"""Bible Louis Segond 1910 (domaine public, ebible.org fraLSG_vpl) → corpus/bible.jsonl.

Un passage = quelques versets consécutifs d'un même chapitre (~900 caractères au plus), pour la comparaison
Coran / Bible en mode savant. Le texte est recopié tel quel (citations vérifiables mot pour mot).
"""
import json
import re
from pathlib import Path

ROOT = Path.home() / "TempsDeDieu"
SRC = ROOT / "corpus/bible/brut/fraLSG_vpl.txt"
OUT = ROOT / "corpus/bible.jsonl"
CIBLE = 900

# code ebible → (nom français, testament)
LIVRES = {
    "GEN": "Genèse", "EXO": "Exode", "LEV": "Lévitique", "NUM": "Nombres", "DEU": "Deutéronome", "JOS": "Josué",
    "JDG": "Juges", "RUT": "Ruth", "1SA": "1 Samuel", "2SA": "2 Samuel", "1KI": "1 Rois", "2KI": "2 Rois",
    "1CH": "1 Chroniques", "2CH": "2 Chroniques", "EZR": "Esdras", "NEH": "Néhémie", "EST": "Esther", "JOB": "Job",
    "PSA": "Psaumes", "PRO": "Proverbes", "ECC": "Ecclésiaste", "SOL": "Cantique des cantiques", "ISA": "Ésaïe",
    "JER": "Jérémie", "LAM": "Lamentations", "EZE": "Ézéchiel", "DAN": "Daniel", "HOS": "Osée", "JOE": "Joël",
    "AMO": "Amos", "OBA": "Abdias", "JON": "Jonas", "MIC": "Michée", "NAH": "Nahum", "HAB": "Habacuc",
    "ZEP": "Sophonie", "HAG": "Aggée", "ZEC": "Zacharie", "MAL": "Malachie",
    "MAT": "Matthieu", "MAR": "Marc", "LUK": "Luc", "JOH": "Jean", "ACT": "Actes", "ROM": "Romains",
    "1CO": "1 Corinthiens", "2CO": "2 Corinthiens", "GAL": "Galates", "EPH": "Éphésiens", "PHI": "Philippiens",
    "COL": "Colossiens", "1TH": "1 Thessaloniciens", "2TH": "2 Thessaloniciens", "1TI": "1 Timothée",
    "2TI": "2 Timothée", "TIT": "Tite", "PHM": "Philémon", "HEB": "Hébreux", "JAM": "Jacques", "1PE": "1 Pierre",
    "2PE": "2 Pierre", "1JO": "1 Jean", "2JO": "2 Jean", "3JO": "3 Jean", "JUD": "Jude", "REV": "Apocalypse",
}
NT = set(list(LIVRES)[list(LIVRES).index("MAT"):])


def versets():
    for l in open(SRC, encoding="utf-8"):
        m = re.match(r"(\w{3}) (\d+):(\d+) (.*)", l.strip())
        if m and m.group(4).strip():
            yield m.group(1), int(m.group(2)), int(m.group(3)), m.group(4).strip()


def passage(code, ch, vs):
    v1, v2 = vs[0][0], vs[-1][0]
    nom = LIVRES[code]
    plage = f"{v1}" if v1 == v2 else f"{v1}-{v2}"
    nt = code in NT
    return {
        "id": f"bible:{code}:{ch}:{plage}", "type": "bible", "grade_class": "bible",
        "grade": f"Bible ({'Nouveau' if nt else 'Ancien'} Testament), traduction Louis Segond 1910 — texte non islamique",
        "livre": nom, "code": code, "testament": "NT" if nt else "AT", "chapitre": ch, "v1": v1, "v2": v2,
        "ref": f"Bible, {nom} {ch}, {plage} (Louis Segond 1910)", "ref_court": f"{nom} {ch}:{plage}",
        "versets": [[v, t] for v, t in vs], "text_fr": " ".join(t for _, t in vs),
        "url": "https://ebible.org/fraLSG/",
    }


def main():
    out, cle, vs = [], None, []
    for code, ch, v, t in versets():
        if (code, ch) != cle or (vs and sum(len(x) for _, x in vs) + len(t) > CIBLE):
            if vs:
                out.append(passage(*cle, vs))
            vs = [] if (code, ch) != cle else vs
            if (code, ch) == cle:
                vs = []
            cle = (code, ch)
        vs.append((v, t))
    if vs:
        out.append(passage(*cle, vs))
    with open(OUT, "w", encoding="utf-8") as f:
        for d in out:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    n_v = sum(len(d["versets"]) for d in out)
    print(f"{len(out)} passages, {n_v} versets, {len({d['code'] for d in out})} livres")


if __name__ == "__main__":
    main()
