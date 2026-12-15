# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Morphologie propre au breton, autour d'Apertium : mutations (démutation des
mots inconnus), formes de kaout, dérivés (lazhourien = lazh(añ) + -our + -ien).
"""

import shutil

from commun.apertium import (
    RE_MOT,
    analyser_mots,
    inconnus_en_contexte,
    mots_inconnus,
    normaliser,
)


# Apertium ramène lui-même les formes mutées des mots qu'il connaît
# (va zad -> tad). Mais un mot qu'il ignore, il en ignore aussi les mutations :
# « zivoull » reste inconnu même si l'on ajoute « divoull » à complements.tsv.
# Pour chaque mot inconnu, on essaie donc ses formes d'origine possibles ;
# la première connue d'Apertium ou des compléments remplace le mot muté.

# initiale observée -> initiales d'origine possibles (préfixes longs d'abord)
DEMUTATIONS = [
    ("c'h", ["k", "g"]),   # spirante k -> c'h ; adoucissante/mixte g -> c'h
    ("kw",  ["gw"]),       # durcissante gw -> kw
    ("w",   ["gw"]),       # adoucissante/mixte gw -> w
    ("v",   ["b", "m"]),   # adoucissante/mixte b -> v, m -> v
    ("f",   ["p"]),        # spirante p -> f
    ("z",   ["t", "d"]),   # spirante t -> z ; adoucissante d -> z
    ("g",   ["k"]),        # adoucissante k -> g
    ("b",   ["p"]),        # adoucissante p -> b
    ("d",   ["t"]),        # adoucissante t -> d
    ("p",   ["b"]),        # durcissante b -> p
    ("t",   ["d"]),        # durcissante/mixte d -> t
    ("k",   ["g"]),        # durcissante g -> k
]


def formes_d_origine(mot):
    """« zivoull » -> ['tivoull', 'divoull'] ; [] si l'initiale ne mute pas."""
    for prefixe, origines in DEMUTATIONS:
        if mot.startswith(prefixe) and len(mot) > len(prefixe) + 1:
            return [o + mot[len(prefixe):] for o in origines]
    return []


# formes de kaout (avoir) qui suivent en / he / o (en doa = il avait) : temps
FORMES_KAOUT = {"doa": "pii", "devoa": "pii", "deus": "pri", "devo": "fti",
                "defe": "cni", "dije": "cni", "divije": "cni", "doe": "past"}


def demuter_inconnus(textes, automorf, connus=frozenset()):
    """Remplace dans les textes les mots inconnus d'Apertium par leur forme
    démutée, si celle-ci est connue d'Apertium ou figure dans « connus »
    (les entrées bretonnes de complements.tsv, en minuscules).
    Un mot n'est démuté que s'il est inconnu dans sa phrase : « doa » de
    « he doa » (elle avait) n'est pas changé en « toa » (tu avais).
    À appliquer après variantes.tsv et avant Apertium.
    Renvoie (textes modifiés, {forme mutée: forme d'origine})."""
    if not automorf or not shutil.which("lt-proc"):
        return list(textes), {}
    textes = [normaliser(t) for t in textes]
    en_contexte = inconnus_en_contexte(textes, automorf)
    mots = {m.lower() for t in textes for m in RE_MOT.findall(t)}
    # formes de kaout (avoir) après en / he / o : jamais démutées (doa n'est pas
    # « toa » muté) ; langues.breton.grammaire.recoller_kaout les rattache au pronom
    inconnus = (mots_inconnus(mots, automorf) & set().union(*en_contexte)) - set(FORMES_KAOUT)
    candidats = {m: formes_d_origine(m) for m in inconnus}
    a_tester = {c for cs in candidats.values() for c in cs if c not in connus}
    refuses = mots_inconnus(a_tester, automorf)
    remplacements = {}
    for mot, cs in candidats.items():
        for c in cs:
            if c in connus or (c in a_tester and c not in refuses):
                remplacements[mot] = c
                break

    def remplacer_dans(inconnus_ici):
        def remplacer(m):
            forme = m.group(0)
            origine = remplacements.get(forme.lower())
            if not origine or forme.lower() not in inconnus_ici:
                return forme
            return origine[0].upper() + origine[1:] if forme[0].isupper() else origine
        return remplacer

    return ([RE_MOT.sub(remplacer_dans(ici), t) for t, ici in zip(textes, en_contexte)],
            remplacements)


# ---------------------------------------------------------------------------
# Dérivés inconnus d'Apertium : lazhourien = lazh(añ) + -our + -ien
# ---------------------------------------------------------------------------
# Suffixes du plus long au plus court ; on en retire au plus deux, puis on
# cherche la base telle quelle ou complétée d'une finale verbale (lazh -> lazhañ).
SUFFIXES = [
    ("adigoù", "diminutif, pluriel"), ("adig", "diminutif"),
    ("erezed", "agents féminins, pluriel"), ("ourien", "agents, pluriel"),
    ("erien", "agents, pluriel"), ("adennoù", "actions ponctuelles, pluriel"),
    ("adenn", "action ponctuelle (une fois)"), ("erezh", "activité, métier"),
    ("erez", "agent féminin, ou machine"), ("entez", "nom de qualité"),
    ("igoù", "diminutif, pluriel"), ("adoù", "contenus, pluriel"),
    ("ennoù", "éléments, pluriel"), ("elloù", "instruments, pluriel"),
    ("ded", "nom de qualité"), ("der", "nom de qualité"), ("dez", "nom de qualité"),
    ("iek", "adjectif"), ("aat", "devenir, rendre"), ("ioù", "pluriel"),
    ("ien", "pluriel"), ("idi", "pluriel"), ("ier", "pluriel"),
    ("enn", "un élément (singulatif)"), ("ell", "instrument"), ("our", "agent"),
    ("ig", "diminutif"), ("ad", "contenu, quantité"), ("er", "agent"),
    ("ek", "adjectif (abondance)"), ("us", "adjectif"), ("iz", "habitants"),
    ("où", "pluriel"), ("ed", "pluriel"), ("iñ", "verbe"), ("añ", "verbe"),
    ("et", "participe passé"),
]
PREFIXES = [
    ("dreist", "au-dessus, sur-"), ("peur", "complètement"), ("gour", "sous, petit"),
    ("dis", "contraire"), ("diz", "contraire"), ("dam", "à demi"), ("rak", "avant, pré-"),
    ("ken", "avec, co-"), ("ad", "de nouveau, re-"), ("di", "sans, privatif"),
]
FINALES_VERBALES = ["añ", "iñ", "out", "a", "at"]
# suffixes qui se greffent sur un radical verbal (lazh-our <- lazhañ) : seuls
# ceux-là autorisent à compléter la base d'une finale verbale
SUFFIXES_DE_VERBE = {"erezed", "ourien", "erien", "adennoù", "adenn", "erezh", "erez",
                     "our", "er", "ell", "elloù", "et"}
RACINE_MIN = 3


def decompositions(mot):
    """Bases possibles d'un mot : [(base, [affixes])], les plus simples d'abord."""
    resultat = []

    def suffixes(radical, affixes, profondeur):
        for suffixe, sens in SUFFIXES:
            if radical.endswith(suffixe) and len(radical) - len(suffixe) >= RACINE_MIN:
                racine = radical[: -len(suffixe)]
                aff = [f"-{suffixe} ({sens})"] + affixes
                resultat.append((racine, aff))
                if suffixe in SUFFIXES_DE_VERBE:
                    resultat.extend((racine + f, aff) for f in FINALES_VERBALES)
                if profondeur > 1:
                    suffixes(racine, aff, profondeur - 1)

    suffixes(mot, [], 2)
    for prefixe, sens in PREFIXES:
        if mot.startswith(prefixe) and len(mot) - len(prefixe) >= RACINE_MIN:
            for reste in [mot[len(prefixe):]] + formes_d_origine(mot[len(prefixe):]):
                aff = [f"{prefixe}- ({sens})"]
                resultat.append((reste, aff))
                avant = len(resultat)
                suffixes(reste, [], 1)
                resultat[avant:] = [(b, aff + a) for b, a in resultat[avant:]]
    # moins d'affixes d'abord, puis la base la plus longue
    return sorted(dict.fromkeys((b, tuple(a)) for b, a in resultat),
                  key=lambda x: (len(x[1]), -len(x[0])))


def lemme_coherent(candidat, analyse):
    """Le lemme d'Apertium ressemble-t-il à la base essayée ? Au moins 3 lettres,
    et même début que la base ou qu'une de ses formes démutées : écarte
    raeed -> rae -> ober (rae est une forme de ober) et c'houziz -> « c »."""
    lemme = normaliser(analyse.split("+")[0].split("<")[0]).lower().replace("\\", "").replace("#", "")
    if len(lemme) < RACINE_MIN:
        return False
    return any(f[:3] == lemme[:3] for f in [candidat] + formes_d_origine(candidat))


def derivations(mots, automorf, connus=frozenset()):
    """Pour des mots inconnus d'Apertium : {mot: (base, analyses de la base ou
    None si elle vient de « connus », [affixes])}. La base doit être connue
    d'Apertium ou figurer dans « connus » (complements.tsv). Les mots mutés
    sont d'abord démutés (vourc'hadig -> bourc'hadig -> bourc'h + -ad + -ig)."""
    if not automorf or not shutil.which("lt-proc"):
        return {}
    candidats = {}
    for mot in {m.lower() for m in mots}:
        liste = []
        for rang, forme in enumerate([mot] + formes_d_origine(mot)):
            note = [] if forme == mot else [f"mutation de {forme}"]
            liste += [(len(a), rang, -len(b), b, note + list(a)) for b, a in decompositions(forme)]
        # le moins d'affixes d'abord, démuté ou non (goueled + -iñ avant c'houel + -ed + -iñ)
        candidats[mot] = [(b, a) for *_, b, a in sorted(liste)]
    a_tester = {b for liste in candidats.values() for b, _ in liste if b not in connus}
    analyses = analyser_mots(a_tester, automorf)
    resultat = {}
    for mot, liste in candidats.items():
        for base, affixes in liste:
            if base in connus:
                resultat[mot] = (base, None, affixes)
                break
            retenues = [a for a in (analyses.get(base) or []) if lemme_coherent(base, a)]
            if retenues:
                resultat[mot] = (base, retenues, affixes)
                break
    return resultat
