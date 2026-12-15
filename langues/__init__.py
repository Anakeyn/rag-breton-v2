# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Modules de langue. Le moteur (rag_breton.py, traduction/) ne sait rien de la
langue traitée : tout ce qui lui est propre est dans langues/<langue>/, choisi
par la configuration (section [langues], clé module) et chargé par
commun/langue.py.

Un module de langue fournit les fonctions suivantes. Celles qui manquent sont
remplacées par celles de langues/aucune (qui ne font rien), si bien qu'un
nouveau module peut commencer vide.

  analyse_complete(textes, automorf, autobil, complements, toponymes)
      -> pour chaque texte, {"lignes": str, "mot_a_mot": str, "notes": [str]} :
         analyse affichée à l'utilisateur, mot à mot et notes pour le LLM
  demuter_inconnus(textes, automorf, connus)
      -> (textes, {forme: forme rétablie}) : formes inconnues de l'analyseur
         ramenées à une forme connue (mutations en breton)
  charger_toponymes(chemin, commune)
      -> {nom: traduction} : noms de lieux protégés pendant l'analyse
  zones_protegees(texte)
      -> [(début, fin)] : passages à ne pas toucher (citations dans la
         langue cible), notamment par variantes.tsv
"""
