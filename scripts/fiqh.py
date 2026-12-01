import json, requests, sys
Q = sys.argv[1:] or [
 "Je souhaite rembourser mon prêt en plusieurs fois, cela est-il halal ?",
 "Est-ce que fumer est haram ?",
 "Puis-je prier assis si je suis fatigué ?",
 "Le crédit immobilier est-il permis ?",
 "Dois-je payer la zakat sur mon salaire ?",
 "Ai-je le droit de jeûner le jour de l'Aïd ?",
]
for q in Q:
    t = ""
    with requests.post("http://127.0.0.1:8200/api/question", json={"question": q}, stream=True, timeout=600) as r:
        for l in r.iter_lines():
            if l: t += json.loads(l).get("texte", "")
    print("=" * 90, "\nQ:", q, "\n" + t, flush=True)
