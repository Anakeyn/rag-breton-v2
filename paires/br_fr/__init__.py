# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Module de paire du breton (interface décrite dans paires/__init__.py) :
- grammaire.py   analyse, règles, mot à mot, notes pour le LLM, toponymes,
                 citations en français ;
- morphologie.py mutations, formes de kaout, dérivés.
"""

from paires.br_fr.grammaire import analyse_complete, charger_toponymes
from paires.br_fr.grammaire import zones_francaises as zones_protegees
from paires.br_fr.morphologie import demuter_inconnus

__all__ = ["analyse_complete", "charger_toponymes", "demuter_inconnus", "zones_protegees"]
