# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Chargement du module de paire choisi par la configuration :

    [langues]
    module = "paires.br_fr"

Sans cette clé : paires.aucune (aucune règle). Une fonction absente du module
est prise dans paires.aucune (voir paires/__init__.py pour l'interface).
"""

import importlib
import sys
from types import SimpleNamespace

from commun.config import reglage

FONCTIONS = ("analyse_complete", "demuter_inconnus", "charger_toponymes", "zones_protegees")
_LANGUE = None


def paire():
    """Le module de paire, chargé une seule fois."""
    global _LANGUE
    if _LANGUE is None:
        try:
            nom = reglage("langues.module")
        except (KeyError, SystemExit):
            nom = "paires.aucune"
        try:
            module = importlib.import_module(nom)
        except ImportError as e:
            sys.exit(f"Module de paire introuvable : {nom} ({e}).\n"
                     "Vérifie la clé « module » de la section [langues] de la configuration.")
        aucune = importlib.import_module("paires.aucune")
        _LANGUE = SimpleNamespace(nom=nom, **{f: getattr(module, f, getattr(aucune, f)) for f in FONCTIONS})
    return _LANGUE
