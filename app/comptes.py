"""Comptes utilisateurs de Temps de DIEU : inscription, connexion, session, quota de questions.

- Mots de passe : scrypt (bibliothèque standard), sel aléatoire par compte ; jamais stockés en clair.
- Session : jeton aléatoire dans un cookie HttpOnly, Secure, SameSite=Lax (90 jours).
- Visiteur sans compte : GRATUITES questions au total, comptées par cookie anonyme ; en plus, une même adresse IP
  ne peut poser que PLAFOND_IP questions sans compte par jour (les opérateurs mobiles partagent une IP entre
  beaucoup d'abonnés : l'IP sert seulement de garde-fou contre l'abus, pas de compteur principal).
- Compte : usage libre, avec un plafond quotidien de protection (PLAFOND_JOUR).
"""
import datetime
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent / "data" / "comptes.sqlite"
GRATUITES = 5
PLAFOND_JOUR = 150
PLAFOND_IP = 40
DUREE_SESSION = datetime.timedelta(days=90)
COOKIE_SESSION, COOKIE_ANONYME = "tdd_session", "tdd_visiteur"
_verrou = threading.Lock()
_essais = {}  # limitation des tentatives de connexion : ip → [horodatages]


def _cx():
    cx = sqlite3.connect(BASE, timeout=10)
    cx.row_factory = sqlite3.Row
    return cx


def initialiser():
    BASE.parent.mkdir(exist_ok=True)
    with _verrou, _cx() as cx:
        cx.executescript("""
        CREATE TABLE IF NOT EXISTS comptes (id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, nom TEXT NOT NULL,
            sel BLOB NOT NULL, empreinte BLOB NOT NULL, cree TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions (jeton TEXT PRIMARY KEY, compte INTEGER NOT NULL, expire TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS anonymes (cle TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS usage (compte INTEGER, jour TEXT, n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (compte, jour));
        """)


def _empreinte(mdp, sel):
    return hashlib.scrypt(mdp.encode(), salt=sel, n=2 ** 14, r=8, p=1, dklen=64)


def _maintenant():
    return datetime.datetime.now(datetime.timezone.utc)


class ErreurCompte(Exception):
    pass


def valider(nom, email, mdp):
    nom, email = (nom or "").strip(), (email or "").strip().lower()
    if not 2 <= len(nom) <= 60:
        raise ErreurCompte("Indique ton prénom ou ton nom (2 à 60 caractères).")
    if not re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,190}\.[a-z]{2,24}", email):
        raise ErreurCompte("Cette adresse e-mail ne semble pas valide.")
    if len(mdp or "") < 8:
        raise ErreurCompte("Le mot de passe doit contenir au moins 8 caractères.")
    if len(mdp) > 200:
        raise ErreurCompte("Mot de passe trop long.")
    return nom, email


def inscrire(nom, email, mdp):
    nom, email = valider(nom, email, mdp)
    sel = secrets.token_bytes(16)
    try:
        with _verrou, _cx() as cx:
            cur = cx.execute("INSERT INTO comptes (email, nom, sel, empreinte, cree) VALUES (?,?,?,?,?)",
                             (email, nom, sel, _empreinte(mdp, sel), _maintenant().isoformat()))
            return cur.lastrowid
    except sqlite3.IntegrityError:
        raise ErreurCompte("Un compte existe déjà avec cette adresse. Connecte-toi.")


def trop_d_essais(ip):
    t = _maintenant().timestamp()
    liste = [x for x in _essais.get(ip, []) if t - x < 900]
    _essais[ip] = liste
    return len(liste) >= 10


def verifier(email, mdp, ip):
    if trop_d_essais(ip):
        raise ErreurCompte("Trop de tentatives. Réessaie dans quelques minutes.")
    with _cx() as cx:
        r = cx.execute("SELECT * FROM comptes WHERE email=?", ((email or "").strip().lower(),)).fetchone()
    if not r or not hmac.compare_digest(_empreinte(mdp or "", r["sel"]), r["empreinte"]):
        _essais.setdefault(ip, []).append(_maintenant().timestamp())
        raise ErreurCompte("Adresse e-mail ou mot de passe incorrect.")
    return r["id"]


def ouvrir_session(compte):
    jeton = secrets.token_urlsafe(32)
    with _verrou, _cx() as cx:
        cx.execute("INSERT INTO sessions VALUES (?,?,?)", (jeton, compte, (_maintenant() + DUREE_SESSION).isoformat()))
    return jeton


def fermer_session(jeton):
    if jeton:
        with _verrou, _cx() as cx:
            cx.execute("DELETE FROM sessions WHERE jeton=?", (jeton,))


def compte_de(jeton):
    """{'id', 'nom', 'email'} du compte connecté, ou None."""
    if not jeton:
        return None
    with _cx() as cx:
        r = cx.execute("SELECT c.id, c.nom, c.email, s.expire FROM sessions s JOIN comptes c ON c.id=s.compte "
                       "WHERE s.jeton=?", (jeton,)).fetchone()
    if not r or r["expire"] < _maintenant().isoformat():
        return None
    return {"id": r["id"], "nom": r["nom"], "email": r["email"]}


def deja_posees(visiteur):
    if not visiteur:
        return 0
    with _cx() as cx:
        r = cx.execute("SELECT n FROM anonymes WHERE cle=?", (f"v:{visiteur}",)).fetchone()
    return r["n"] if r else 0


def etat(compte, visiteur, ip):
    """Ce que la page doit afficher : connecté ou non, questions gratuites restantes."""
    if compte:
        return {"connecte": True, "nom": compte["nom"], "email": compte["email"], "restantes": None}
    return {"connecte": False, "restantes": max(0, GRATUITES - deja_posees(visiteur)), "gratuites": GRATUITES}


def autoriser(compte, visiteur, ip):
    """Compte la question si elle est permise. Renvoie None si oui, sinon le motif du refus."""
    jour = _maintenant().date().isoformat()
    with _verrou, _cx() as cx:
        if compte:
            r = cx.execute("SELECT n FROM usage WHERE compte=? AND jour=?", (compte["id"], jour)).fetchone()
            if r and r["n"] >= PLAFOND_JOUR:
                return "plafond"
            cx.execute("INSERT INTO usage VALUES (?,?,1) ON CONFLICT(compte, jour) DO UPDATE SET n=n+1", (compte["id"], jour))
            return None
        cv, ci = f"v:{visiteur}", f"ip:{ip}:{jour}"
        nv = (cx.execute("SELECT n FROM anonymes WHERE cle=?", (cv,)).fetchone() or {"n": 0})["n"]
        ni = (cx.execute("SELECT n FROM anonymes WHERE cle=?", (ci,)).fetchone() or {"n": 0})["n"]
        if not visiteur or nv >= GRATUITES or ni >= PLAFOND_IP:
            return "compte_requis"
        for k in (cv, ci):
            cx.execute("INSERT INTO anonymes VALUES (?,1) ON CONFLICT(cle) DO UPDATE SET n=n+1", (k,))
        return None

initialiser()
