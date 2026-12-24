# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Configuration (fichier TOML, breton.toml par défaut), chemins de l'index,
lecture de son état et petits utilitaires.

Partagé par la préparation (qui écrit l'index) et la traduction (qui le lit).

Le fichier de configuration est choisi, dans l'ordre : option --config,
variable d'environnement RAG_CONFIG, breton.toml à la racine du projet.
"""

import argparse
import json
import os
import sys
import tomllib


RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DEFAUT = os.path.join(RACINE, "breton.toml")

# clés que le fichier doit contenir (section.clé)
CLES_OBLIGATOIRES = [
    "langues.source", "langues.cible", "langues.nom_source", "langues.nom_cible",
    "serveurs.chat", "serveurs.embedding",
    "modeles.embedding", "modeles.lot_embedding", "modeles.chat",
    "modeles.temperature", "modeles.graine",
    "pretraitement.abreviations", "pretraitement.caracteres",
    "chemins.index", "chemins.complements", "chemins.variantes", "chemins.toponymes",
    "consignes.systeme", "consignes.systeme_mot_a_mot", "consignes.legende_mot_a_mot",
    "consignes.legende_memoire", "consignes.question_defaut", "consignes.traduire_texte",
    "consignes.fin_si_inconnus", "consignes.fin_sans_inconnus", "consignes.traduire_une",
    "consignes.traduire_lot", "consignes.question_utilisateur",
    "consignes.contexte_precedent", "traduction.phrases_precedentes",
]
# section [apertium] facultative (sans elle : mode direct, voir README) ;
# si elle est là, elle doit être complète
CLES_APERTIUM = ["apertium.paire", "apertium.paquets", "apertium.dossiers", "apertium.lot"]

_config = None
_dossier = RACINE


def charger_config(chemin=None):
    """Lit le fichier de configuration et vérifie qu'il est complet."""
    global _config, _dossier
    chemin = chemin or os.environ.get("RAG_CONFIG") or CONFIG_DEFAUT
    try:
        with open(chemin, "rb") as f:
            config = tomllib.load(f)
    except OSError as e:
        sys.exit(f"Configuration introuvable : {chemin} ({e.strerror}).")
    except tomllib.TOMLDecodeError as e:
        sys.exit(f"Erreur dans {chemin} : {e}")
    obligatoires = CLES_OBLIGATOIRES + (CLES_APERTIUM if "apertium" in config else [])
    manquantes = [c for c in obligatoires if _valeur(config, c) is None]
    if manquantes:
        sys.exit(f"Clés absentes de {chemin} : {', '.join(manquantes)}\n"
                 f"(modèle complet : {CONFIG_DEFAUT})")
    _config, _dossier = config, os.path.dirname(os.path.abspath(chemin))
    return config


def config_depuis_ligne_de_commande(argv=None):
    """Repère --config dans la ligne de commande, où qu'elle soit, et charge
    le fichier avant la construction des autres options (dont il donne les
    valeurs par défaut)."""
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--config", default=None)
    connus, _ = pre.parse_known_args(argv)
    return charger_config(connus.config)


def _valeur(config, cle):
    noeud = config
    for partie in cle.split("."):
        if not isinstance(noeud, dict) or partie not in noeud:
            return None
        noeud = noeud[partie]
    return noeud


def reglage(cle, defaut=None):
    """reglage("apertium.paire") -> "br-fr" (charge la configuration au besoin).
    defaut : valeur d'un réglage facultatif absent du fichier."""
    if _config is None:
        charger_config()
    valeur = _valeur(_config, cle)
    if valeur is None and defaut is not None:
        return defaut
    if valeur is None:
        sys.exit(f"Réglage absent de la configuration : {cle}")
    return valeur


def chemin_reglage(cle):
    """Chemin lu dans la configuration, relatif au dossier du fichier de
    configuration (et non au dossier courant)."""
    valeur = os.path.expanduser(reglage(cle))
    return valeur if os.path.isabs(valeur) else os.path.join(_dossier, valeur)


def apertium_configure():
    """La configuration a-t-elle une section [apertium] ?"""
    if _config is None:
        charger_config()
    return "apertium" in _config


def consigne(nom):
    """Texte d'une consigne au modèle (section [consignes])."""
    return reglage(f"consignes.{nom}")


def chemin_phrases(dossier):
    return os.path.join(dossier, "phrases.jsonl")


def charger_phrases(dossier):
    chemin = chemin_phrases(dossier)
    if not os.path.exists(chemin):
        sys.exit(f"Index introuvable ({chemin}). Lance d'abord :\n"
                 "  python3 rag_breton_preparation.py <fichier des phrases>")
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f]


def chemins_vecteurs(dossier):
    """vecteurs.npy : une ligne par phrase, dans l'ordre de phrases.jsonl.
    vecteurs.json : état de l'indexation (nombre de lignes déjà calculées)."""
    return os.path.join(dossier, "vecteurs.npy"), os.path.join(dossier, "vecteurs.json")


def lire_etat(dossier):
    _, chemin = chemins_vecteurs(dossier)
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def empreinte(phrases):
    """Empreinte du texte des phrases : des vecteurs ne valent que pour ces phrases-là."""
    import hashlib
    h = hashlib.sha256()
    for p in phrases:
        h.update(p["br"].encode("utf-8") + b"\n")
    return h.hexdigest()[:16]


def etat_compatible(etat, phrases, modele):
    """L'état correspond-il à ce corpus et à ce modèle d'embedding ?
    (l'empreinte n'est vérifiée que si l'état en contient une : les index
    construits avant son ajout restent utilisables)"""
    return bool(
        etat and etat.get("n") == len(phrases) and etat.get("modele") == modele
        and etat.get("premier") == phrases[0]["id"] and etat.get("dernier") == phrases[-1]["id"]
        and etat.get("empreinte", empreinte(phrases)) == empreinte(phrases)
    )


def duree(secondes):
    """12,3 s  ou  4 min 05 s"""
    if secondes < 60:
        return f"{secondes:.1f} s".replace(".", ",")
    m, s = divmod(int(round(secondes)), 60)
    return f"{m} min {s:02d} s"
