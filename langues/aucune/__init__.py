# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Module de langue vide : aucune règle de grammaire, aucune analyse. Le LLM
travaille alors avec la recherche hybride et, si une paire Apertium est
configurée, avec les gloses et la traduction d'Apertium. Point de départ d'un
nouveau module (voir langues/__init__.py) ou d'un RAG sectoriel sans
traduction.
"""


def analyse_complete(textes, automorf, autobil, complements=None, toponymes=None):
    return [{"lignes": "", "mot_a_mot": "", "notes": []} for _ in textes]


def demuter_inconnus(textes, automorf, connus=frozenset()):
    return list(textes), {}


def charger_toponymes(chemin, commune=None):
    return {}


def zones_protegees(texte):
    return []
