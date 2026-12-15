# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Outils de texte communs à toutes les langues : fichiers personnels
(complements.tsv, variantes.tsv) et découpage d'un texte en phrases.
Rien ici ne dépend de la langue traitée ; ce qui en dépend est dans
langues/<langue>/ (voir commun/langue.py).
"""

import os
import re
import sys

from commun.apertium import normaliser


def charger_complements(chemin):
    """complements.tsv : « breton<TAB>traduction », une entrée par ligne, mot
    ou expression (« e dalc'h »). Lignes vides et lignes en # ignorées.
    Ces entrées ont priorité sur Apertium."""
    complements = {}
    if not chemin or not os.path.exists(chemin):
        return complements
    with open(chemin, encoding="utf-8") as f:
        for num, ligne in enumerate(f, start=1):
            ligne = ligne.rstrip("\n")
            if not ligne.strip() or ligne.lstrip().startswith("#"):
                continue
            breton, tab, francais = ligne.partition("\t")
            if not tab or not breton.strip() or not francais.strip():
                print(f"({chemin}, ligne {num} ignorée : il faut « breton<TAB>traduction »)",
                      file=sys.stderr)
                continue
            cle = " ".join(normaliser(breton).lower().split())
            complements[cle] = francais.strip()
    return complements


def charger_variantes(chemin):
    """variantes.tsv : « forme dialectale ou ancienne<TAB>forme unifiée », une
    par ligne (deus → eus, errued → erruet). Lignes vides et lignes en #
    ignorées. Appliqué au texte AVANT Apertium, qui ne connaît que le breton
    unifié (peurunvan)."""
    variantes = []
    if not chemin or not os.path.exists(chemin):
        return variantes
    with open(chemin, encoding="utf-8") as f:
        for num, ligne in enumerate(f, start=1):
            ligne = ligne.rstrip("\n")
            if not ligne.strip() or ligne.lstrip().startswith("#"):
                continue
            forme, tab, unifiee = ligne.partition("\t")
            unifiee = unifiee.split("\t")[0].strip()     # 3e colonne : commentaire
            if not tab or not forme.strip() or not unifiee:
                print(f"({chemin}, ligne {num} ignorée : il faut « forme<TAB>forme unifiée »)",
                      file=sys.stderr)
                continue
            motif = re.compile(r"(?<![\w'])" + re.escape(normaliser(forme.strip()))
                               + r"(?![\w'])", re.IGNORECASE)
            variantes.append((motif, unifiee))
    return variantes


def appliquer_variantes(texte, variantes, zones_protegees=None):
    """Remplace les formes dialectales par la forme unifiée, en gardant la
    majuscule initiale. Renvoie le texte et la liste des remplacements faits.
    zones_protegees(texte) donne les passages à laisser intacts (début, fin),
    par exemple les citations dans la langue cible : fourni par le module de
    langue (langue().zones_protegees)."""
    texte = normaliser(texte)
    faits = []
    morceaux, debut = [], 0
    for d, f in (zones_protegees(texte) if zones_protegees else []):
        morceaux += [(texte[debut:d], True), (texte[d:f], False)]
        debut = f
    morceaux.append((texte[debut:], True))
    resultat = []
    for morceau, breton in morceaux:
        if breton:
            for motif, unifiee in variantes:
                def remplacer(m):
                    nouveau = unifiee[:1].upper() + unifiee[1:] if m.group(0)[:1].isupper() else unifiee
                    faits.append(f"{m.group(0)} → {nouveau}")
                    return nouveau
                morceau = motif.sub(remplacer, morceau)
        resultat.append(morceau)
    return "".join(resultat), list(dict.fromkeys(faits))


_RE_FIN_PHRASE = re.compile(r"(?:(?<=[?!…])|(?<=[a-zà-ÿ0-9)\"»”]\.)|(?<=[A-ZÀ-ÖØ-Þ]{2}\.)"
                            r"|(?<=[.?!…][\"»”]))"
                           r"\s+(?=[«\"“]?\s*[A-ZÀ-ÖØ-Þ])")


def guillemets_ouverts(texte):
    """Le texte laisse-t-il des guillemets ouverts ? (« sans », “ sans ”,
    ou nombre impair de guillemets droits)"""
    return (texte.count("«") > texte.count("»") or texte.count("“") > texte.count("”")
            or texte.count('"') % 2 == 1)


def recoller_guillemets(morceaux, joint=" "):
    """Recolle les morceaux coupés à l'intérieur de guillemets :
    « La honte et le châtiment. Imposer le français… » reste d'un seul tenant
    (sans cela, la règle des citations françaises ne reconnaissait plus le titre)."""
    resultat = []
    for m in morceaux:
        # au-delà de 2 × MOTS_MAX mots, un guillemet jamais refermé (faute de
        # frappe) ne doit pas recoller tout le reste du texte
        if (resultat and guillemets_ouverts(resultat[-1])
                and len((resultat[-1] + joint + m).split()) <= 2 * MOTS_MAX):
            resultat[-1] += joint + m
        else:
            resultat.append(m)
    return resultat


class _FinDePhrase:
    """Comme l'expression régulière de fin de phrase, mais split() ne coupe
    jamais à l'intérieur de guillemets. Les autres méthodes (search, finditer…)
    sont celles de l'expression régulière."""
    def split(self, texte):
        return recoller_guillemets(_RE_FIN_PHRASE.split(texte))

    def __getattr__(self, nom):
        return getattr(_RE_FIN_PHRASE, nom)


RE_FIN_PHRASE = _FinDePhrase()

# au-delà de MOTS_MAX mots, une phrase est coupée aux points-virgules et aux
# points de suspension : Gemma traduit mal les très longues phrases
MOTS_MAX = 40
MOTS_MIN = 6          # jamais de morceau plus court (« ha me : ugent ! » reste attaché)
RE_COUPURE_LONGUE = re.compile(r"(?<=;)\s+|(?<=…)\s+|(?<=\.\.\.)\s+")


def decouper_longue(phrase, maximum=MOTS_MAX, minimum=MOTS_MIN):
    """Coupe une phrase de plus de « maximum » mots aux « ; » et aux « … »,
    en regroupant les morceaux pour qu'ils restent sous le maximum quand c'est
    possible, et sans jamais laisser un morceau de moins de « minimum » mots.
    Une phrase sans « ; » ni « … » reste entière."""
    nb = lambda t: len(t.split())
    if nb(phrase) <= maximum:
        return [phrase]
    morceaux = recoller_guillemets([m for m in RE_COUPURE_LONGUE.split(phrase) if m.strip()])
    resultat, courant = [], ""
    for m in morceaux:
        if courant and nb(courant) + nb(m) > maximum and nb(courant) >= minimum:
            resultat.append(courant)
            courant = m
        else:
            courant = f"{courant} {m}".strip()
    if courant:
        if resultat and nb(courant) < minimum:
            resultat[-1] += " " + courant
        else:
            resultat.append(courant)
    return resultat
