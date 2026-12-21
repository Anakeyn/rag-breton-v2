# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
demarrer_serveurs.py — démarrer, vérifier ou arrêter les serveurs des modèles
=============================================================================

Deux serveurs llama-server (llama.cpp, logiciel libre sous licence MIT), décrits
dans la section [llama_cpp] de breton.toml :
  chat        modèle de chat (Qwen3.6-35B-A3B par défaut, ou Gemma 4) :
              traduction et réponses (commandes phrase et demande)
  embedding   bge-m3 : recherche par le sens et construction de l'index

Exemples :
  python3 demarrer_serveurs.py                      # les deux
  python3 demarrer_serveurs.py --seulement chat     # modèle de chat seul (commande phrase)
  python3 demarrer_serveurs.py --config breton-gemma.toml --seulement chat   # avec Gemma
  python3 demarrer_serveurs.py --etat               # lesquels répondent ?
  python3 demarrer_serveurs.py --arreter            # arrêter ceux qu'on a lancés

Un serveur qui répond déjà n'est pas relancé. Les serveurs tournent en tâche
de fond ; leurs messages vont dans journaux/chat.log et journaux/embedding.log.
"""

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from urllib.parse import urlparse

import requests

from commun.config import chemin_reglage, config_depuis_ligne_de_commande, reglage

SERVEURS = ("chat", "embedding")


def racine(url):
    """http://127.0.0.1:8080/v1 -> http://127.0.0.1:8080"""
    u = urlparse(url)
    return f"{u.scheme}://{u.netloc}"


def etat(nom):
    """'prêt', 'chargement' (le modèle se charge) ou None (rien n'écoute)."""
    try:
        r = requests.get(racine(reglage(f"serveurs.{nom}")) + "/health", timeout=3)
    except requests.RequestException:
        return None
    return "prêt" if r.status_code == 200 else "chargement"


def modele_annonce(nom):
    try:
        donnees = requests.get(f"{reglage(f'serveurs.{nom}')}/models", timeout=5).json()["data"]
        return ", ".join(m["id"] for m in donnees)
    except (requests.RequestException, ValueError, KeyError):
        return "?"


def fichier_pid(nom):
    return os.path.join(chemin_reglage("llama_cpp.journaux"), f"{nom}.pid")


def programme():
    p = os.path.expanduser(reglage("llama_cpp.programme"))
    trouve = shutil.which(p)
    if not trouve:
        sys.exit(f"llama-server introuvable : {p}\n"
                 "Installez llama.cpp, ou indiquez le chemin complet du programme "
                 "dans [llama_cpp] programme = …")
    return trouve


def commande(nom):
    gguf = chemin_reglage(f"llama_cpp.fichier_{nom}")
    if not os.path.exists(gguf):
        sys.exit(f"Fichier du modèle introuvable : {gguf}\n"
                 f"Indiquez-le dans [llama_cpp] fichier_{nom} = … ; les modèles déjà "
                 "téléchargés par LM Studio se trouvent avec :\n"
                 "  find ~/.lmstudio/models -name '*.gguf'")
    u = urlparse(reglage(f"serveurs.{nom}"))
    return ([programme(), "-m", gguf, "--host", u.hostname, "--port", str(u.port)]
            + list(reglage(f"llama_cpp.options_{nom}")))


def fin_du_journal(chemin, n=15):
    try:
        with open(chemin, encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-n:])
    except OSError:
        return ""


def alias_attendu(nom):
    """Nom sous lequel la configuration fait annoncer le modèle (option --alias
    de options_chat ou options_embedding), ou None s'il n'y en a pas."""
    options = list(reglage(f"llama_cpp.options_{nom}") or [])
    if "--alias" in options and options.index("--alias") + 1 < len(options):
        return options[options.index("--alias") + 1]
    return None


def demarrer(nom):
    deja = etat(nom)
    if deja:
        attendu, present = alias_attendu(nom), modele_annonce(nom)
        if deja == "prêt" and attendu and attendu not in present.split(", "):
            # un autre modèle occupe déjà le port : on ne le garde pas en silence,
            # sinon les traductions partiraient vers ce modèle-là
            print(f"{nom} : le port est déjà occupé par un AUTRE modèle ({present}),\n"
                  f"  alors que la configuration demande « {attendu} ».\n"
                  f"  Arrêtez-le d'abord : python3 demarrer_serveurs.py --arreter --seulement {nom}\n"
                  f"  puis relancez cette commande.", file=sys.stderr)
            return False
        print(f"{nom} : déjà lancé ({deja}) sur {reglage(f'serveurs.{nom}')}"
              + (f" ({present})" if deja == "prêt" else ""))
        return deja == "prêt" or attendre(nom, None, None)
    cmd = commande(nom)
    dossier = chemin_reglage("llama_cpp.journaux")
    os.makedirs(dossier, exist_ok=True)
    journal = os.path.join(dossier, f"{nom}.log")
    print(f"{nom} : lancement…\n  {' '.join(cmd)}\n  journal : {journal}")
    with open(journal, "w", encoding="utf-8") as sortie:
        proc = subprocess.Popen(cmd, stdout=sortie, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, start_new_session=True)
    with open(fichier_pid(nom), "w") as f:
        f.write(str(proc.pid))
    return attendre(nom, proc, journal)


def attendre(nom, proc, journal):
    """Attend que le modèle soit chargé (/health répond 200)."""
    debut, limite = time.monotonic(), reglage("llama_cpp.attente")
    while time.monotonic() - debut < limite:
        if proc is not None and proc.poll() is not None:
            print(f"{nom} : le serveur s'est arrêté (code {proc.returncode}). "
                  f"Fin du journal :\n{fin_du_journal(journal)}", file=sys.stderr)
            return False
        if etat(nom) == "prêt":
            print(f"{nom} : prêt en {time.monotonic() - debut:.0f} s "
                  f"({modele_annonce(nom)})")
            return True
        time.sleep(2)
    print(f"{nom} : toujours pas prêt après {limite} s ; voir le journal "
          f"{journal or ''}", file=sys.stderr)
    return False


def arreter_par_port(nom):
    """Arrête un llama-server lancé autrement que par ce script (autre terminal,
    ancienne session) : on le retrouve par son port."""
    port = urlparse(reglage(f"serveurs.{nom}")).port
    r = subprocess.run(["pkill", "-f", f"llama-server.*--port {port}( |$)"])
    if r.returncode == 0:
        for _ in range(15):                 # attendre que le port se libère
            if etat(nom) is None:
                break
            time.sleep(1)
        print(f"{nom} : serveur arrêté (trouvé par son port {port})")
    else:
        print(f"{nom} : aucun serveur à arrêter")


def arreter(nom):
    try:
        with open(fichier_pid(nom)) as f:
            pid = int(f.read())
    except (OSError, ValueError):
        if etat(nom):
            arreter_par_port(nom)           # il répond, mais n'a pas été lancé ici
        else:
            print(f"{nom} : aucun serveur lancé")
        return
    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(15):                 # attendre que le port se libère
            if etat(nom) is None:
                break
            time.sleep(1)
        print(f"{nom} : arrêté (processus {pid})")
    except ProcessLookupError:
        print(f"{nom} : déjà arrêté")
    os.remove(fichier_pid(nom))
    if etat(nom):                           # un autre serveur répond encore sur ce port
        arreter_par_port(nom)


def main():
    config_depuis_ligne_de_commande()
    ap = argparse.ArgumentParser(description="Démarrer, vérifier ou arrêter les serveurs "
                                             "llama-server des modèles")
    ap.add_argument("--config", default=None, metavar="FICHIER.toml",
                    help="fichier de configuration (défaut : breton.toml)")
    ap.add_argument("--seulement", choices=SERVEURS, help="un seul des deux serveurs")
    groupe = ap.add_mutually_exclusive_group()
    groupe.add_argument("--etat", action="store_true", help="afficher l'état des serveurs")
    groupe.add_argument("--arreter", action="store_true", help="arrêter les serveurs lancés")
    args = ap.parse_args()
    noms = [args.seulement] if args.seulement else list(SERVEURS)
    if args.etat:
        for nom in noms:
            e = etat(nom)
            print(f"{nom:9} {reglage(f'serveurs.{nom}'):28} "
                  + (f"{e} ({modele_annonce(nom)})" if e == "prêt" else e or "arrêté"))
    elif args.arreter:
        for nom in noms:
            arreter(nom)
    else:
        ok = [demarrer(nom) for nom in noms]
        sys.exit(0 if all(ok) else 1)


if __name__ == "__main__":
    main()
