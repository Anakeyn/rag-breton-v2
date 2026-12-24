# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Mode m2m100 : la traduction est faite par un petit modèle de traduction
(celui de Loïc Grobol par défaut, licence MIT) au lieu du modèle de chat.
Ni llama-server, ni index, ni bge-m3. Réglages : section [m2m100].

Le modèle tourne dans un processus à part (ouvrier_m2m100.py) : torch et
transformers peuvent rester dans leur propre environnement, et la mémoire est
rendue dès que la traduction est finie.
"""

import json
import os
import signal
import subprocess
import sys

from commun.config import reglage

MODELE = "lgrobol/m2m100_418M_br_fr"
OUVRIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ouvrier_m2m100.py")


def modele_m2m100():
    return reglage("m2m100.modele", MODELE)


def python_m2m100():
    """Interpréteur de l'environnement où torch est installé ; vide : celui-ci."""
    chemin = os.path.expanduser(reglage("m2m100.python", ""))
    if not chemin:
        return sys.executable
    if not os.path.exists(chemin):
        sys.exit(f"Mode m2m100 : Python introuvable ({chemin}).\n"
                 "Crée cet environnement (voir « Mode m2m100 » dans le README) ou corrige "
                 "[m2m100] python dans la configuration.")
    return chemin


def traduire_m2m100(textes):
    """Traduit les textes un à un, dans l'ordre (générateur)."""
    demande = {"modele": modele_m2m100(), "source": reglage("langues.source"),
               "cible": reglage("langues.cible"), "lot": reglage("m2m100.lot", 8),
               "textes": textes}
    # bouton « Arrêter » de l'interface web (SIGTERM) : passer par le finally
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    # -P : le dossier traduction/ ne masque aucun module de transformers
    proc = subprocess.Popen([python_m2m100(), "-P", OUVRIER], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True, encoding="utf-8",
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    recues = 0
    try:
        try:
            json.dump(demande, proc.stdin)
            proc.stdin.close()
        except BrokenPipeError:
            pass                        # l'ouvrier a déjà affiché son erreur
        for ligne in proc.stdout:
            recues += 1
            yield json.loads(ligne)
        if proc.wait() != 0 or recues != len(textes):
            sys.exit(f"Le modèle m2m100 s'est arrêté après {recues} phrase(s) sur {len(textes)}.")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
