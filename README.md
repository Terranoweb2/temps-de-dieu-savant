# Temps de DIEU Savant

[![Site](https://img.shields.io/badge/Site-tempsdedieu.org-a9431c)](https://tempsdedieu.org) [![Modèle](https://img.shields.io/badge/Mod%C3%A8le-Hugging%20Face-ffb000)](https://huggingface.co/Voietv/Temps-de-DIEU-Savant-9B) [![Code](https://img.shields.io/badge/Code-GitHub-181717?logo=github)](https://github.com/Terranoweb2/temps-de-dieu-savant)

Assistant de savoir islamique sunnite, en français, conçu par le **Dr TOH Jean Georges Glacia** avec **VOIE TV**.
En service sur **[tempsdedieu.org](https://tempsdedieu.org)** · modèle sur **[Hugging Face](https://huggingface.co/Voietv/Temps-de-DIEU-Savant-9B)**.

## Principe : l'authenticité des sources

Aucun verset, hadith, degré ou référence n'est affiché sans avoir été vérifié mot pour mot dans la base de textes. **C'est l'application, pas le modèle, qui écrit les références.**

Le parcours d'une question :

1. **Accueil** : salutations, « qui es-tu ? », « hadith n° X de… » → réponse directe, sans modèle (`app/conversation.py`).
2. **Recherche** hybride : sens (encodeur multilingue) + mots exacts (BM25), question traduite en arabe pour les livres anciens (`scripts/rag.py`, `scripts/savant.py`).
3. **Tri** par un reclasseur : seuls les textes pertinents restent.
4. **Rédaction** par le modèle à partir des sources numérotées [n].
5. **Contrôle** de chaque citation « … » [n] contre le texte source (`scripts/savant.py`, `scripts/citations.py`) :
   - citation presque exacte → remplacée par le texte exact ;
   - citation introuvable → guillemets retirés et signalement ;
   - renvoi [n] inexistant → retiré ;
   - source mal nommée par le modèle (verset, n° de hadith, auteur) → étiquette retirée ;
   - question de licite / illicite → aucun verdict du modèle, textes et renvoi vers un savant.
6. **Références** écrites par l'application, avec le degré de chaque hadith ; chaque réponse est journalisée.

## Conversation vocale en temps réel

Le mode vocal (`/api/vocal`) est pensé comme un échange entre deux personnes :

- réponses courtes et parlées, sans liste ni référence lue à voix haute, avec une question de relance ;
- la réponse est diffusée **phrase par phrase** : chaque phrase passe le contrôle des citations, puis part aussitôt vers la synthèse vocale ;
- fin de parole détectée après un court silence, courte réaction orale si la réponse tarde, et **interruption possible à la voix** ;
- environ 3,5 s entre la fin de la question et la première parole (RTX 5080).

## Application Android

**Télécharger l'APK : [dernière version sur GitHub](https://github.com/Terranoweb2/temps-de-dieu-savant/releases/latest)** ou [tempsdedieu.org/temps-de-dieu-1.0.1.apk](https://tempsdedieu.org/temps-de-dieu-1.0.1.apk) (Android 7 et plus récent).

Le dossier `android/` contient une application native légère qui ouvre tempsdedieu.org en plein écran :
micro autorisé pour la conversation vocale, session du compte conservée, bouton retour qui ferme d'abord les panneaux ouverts,
liens vers les sources externes ouverts dans le navigateur, écran « Pas de connexion » hors ligne.

Construction sans Gradle (outils du SDK Android : aapt2, d8, apksigner) :

```bash
cd android && ./construire.sh 3 1.0.2            # demande une clé de signature dans $TDD_CLE_ANDROID
cd android && TDD_TEST=1 ./construire.sh 3 1.0.2 # version de test inspectable (débogage WebView), jamais à distribuer
```

Le script télécharge androidx.webkit 1.11.0 et androidx.annotation 1.2.0 depuis Google Maven (versions et empreintes
SHA-256 épinglées, licence Apache 2.0) : ils servent au pont `WebViewCompat.addWebMessageListener`, limité à l'origine
`https://tempsdedieu.org` et au cadre principal. Sur une WebView trop ancienne, la session est enregistrée par l'application
seule (toutes les 15 s, à la mise en arrière-plan et après chaque requête de compte).

## Comptes

`app/comptes.py` : 5 questions gratuites sans compte, puis un compte gratuit (prénom, e-mail, mot de passe).
Mots de passe chiffrés (scrypt, sel par compte), session dans un cookie HttpOnly et Secure, tentatives de connexion limitées.
Les outils lancés sur la machine (audit, tests) ne sont pas soumis au quota.

## Contenu du dépôt

| Dossier | Contenu |
|---|---|
| `app/` | Serveur (FastAPI), page web installable, comptes, conversation vocale |
| `scripts/` | Construction du corpus et des index, recherche, contrôles, audit, distillation, DPO, évaluations |
| `config/` | Configurations d'entraînement, script DPO, Modelfile Ollama |
| `android/` | Application Android (WebView native, Java, sans dépendance) |

**Le corpus n'est pas inclus** : plusieurs traductions appartiennent à leurs éditeurs. Les scripts `scripts/build_*.py` indiquent comment le reconstruire à partir des sources d'origine.

## Installation (résumé)

```bash
pip install fastapi uvicorn requests sentence-transformers rank-bm25 numpy
# Modèles à définir (identifiants ou chemins) :
export TDD_ENCODEUR=...        # encodeur de phrases multilingue (FR/AR)
export TDD_RECLASSEUR=...      # reclasseur question/passage
export TDD_MODELE_SAVANT=temps-de-dieu-savant
ollama create temps-de-dieu-savant -f config/Modelfile   # avec le fichier GGUF de Hugging Face
python scripts/build_corpus.py && python scripts/build_index.py
cd app && python server.py     # http://127.0.0.1:8200
```

## Vérifier la rigueur

```bash
python scripts/test_savant.py      # mode savant : chaque citation affichée vérifiée dans sa source
python scripts/audit.py            # mode « citations seulement » : audit indépendant A1–A7
```

Résultats du 1er décembre 2026 : 17/17 réponses sans citation inexacte au test du site ; 80,8 % des citations exactes **avant** contrôle chez le modèle seul. Détails sur la page Hugging Face.

## Limites

Les citations sont vérifiées, pas les phrases d'explication du modèle. Pas de fatwa personnelle. Préversion (v1).

## Licence

Apache 2.0. Conception : Dr TOH Jean Georges Glacia, avec VOIE TV.
