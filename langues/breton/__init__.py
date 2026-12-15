# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Module de langue du breton (interface décrite dans langues/__init__.py) :
- grammaire.py   analyse, règles, mot à mot, notes pour le LLM, toponymes,
                 citations en français ;
- morphologie.py mutations, formes de kaout, dérivés.
"""

from langues.breton.grammaire import analyse_complete, charger_toponymes
from langues.breton.grammaire import zones_francaises as zones_protegees
from langues.breton.morphologie import demuter_inconnus

__all__ = ["analyse_complete", "charger_toponymes", "demuter_inconnus", "zones_protegees"]
