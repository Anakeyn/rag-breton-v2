# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Appels à Apertium (paire br-fr, ou celle de la configuration) : lemmatisation,
analyse morphologique,
désambiguïsation, dictionnaire bilingue et traduction automatique.

Sert à l'indexation (lemmes des 100 000 phrases) comme à l'analyse des questions
et des leçons.
"""

import glob
import os
import re
import shlex
import shutil
import subprocess
import sys

from commun.config import apertium_configure, reglage


# Catégories glosées (les mots-outils et les noms propres sont ignorés)
CATEGORIES_GLOSEES = {"n": "n.", "adj": "adj.", "adv": "adv.", "vblex": "v."}
RE_UNITE = re.compile(r"\^((?:\\.|[^$\\])*)\$")
RE_SLASH = re.compile(r"(?<!\\)/")
class _MotifDeMot:
    """Motif d'un mot de la langue source, lu dans la configuration
    ([langues] motif_mot ; par défaut des lettres seules). Compilé à la première
    utilisation, une fois la configuration choisie (--config) chargée. En
    breton, il garde « c'h » dans le mot : merc'hed."""
    _motif = None

    def __getattr__(self, nom):
        if _MotifDeMot._motif is None:
            _MotifDeMot._motif = re.compile(_reglage_facultatif("langues.motif_mot", r"[^\W\d_]+"))
        return getattr(_MotifDeMot._motif, nom)


def _reglage_facultatif(cle, defaut):
    try:
        return reglage(cle)
    except SystemExit:
        return defaut


RE_MOT = _MotifDeMot()
CARACTERES_RESERVES = re.compile(r"([\[\]\\^$/@<>{}])")


# apostrophes typographiques et signes approchants (prime ′, accent ´, ‘, `)
RE_APOSTROPHES = re.compile("[’ʼ′‘`´]")


def normaliser(texte):
    """Apostrophes typographiques -> apostrophe droite (c’h, c′h -> c'h)."""
    return RE_APOSTROPHES.sub("'", texte)


def fichier_paire(suffixe):
    """Nom d'un fichier compilé de la paire : fichier_paire("automorf.bin")
    -> br-fr.automorf.bin"""
    return f"{reglage('apertium.paire')}.{suffixe}"


def trouver_automorf(chemin=None):
    """Cherche l'analyseur compilé (br-fr.automorf.bin) dans les dossiers
    indiqués par la configuration. None si la configuration n'a pas de section
    [apertium] (mode direct)."""
    if chemin:
        return chemin
    if not apertium_configure():
        return None
    candidats = []
    for dossier in reglage("apertium.dossiers"):
        candidats += glob.glob(os.path.join(dossier, fichier_paire("automorf.bin")))
    return candidats[0] if candidats else None


def message_installation():
    if not apertium_configure():
        return "pas de section [apertium] dans la configuration"
    return f"sudo apt install {reglage('apertium.paquets')}"


def nom_paire():
    """« br-fr », ou « (aucune) » sans section [apertium]."""
    return reglage("apertium.paire") if apertium_configure() else "(aucune)"


def lemmes_secours(texte):
    """Sans Apertium : simples mots en minuscules (les mutations ne sont pas gérées)."""
    return RE_MOT.findall(normaliser(texte).lower())


def unites(segment):
    """Unités de la sortie de lt-proc, avec les mots inconnus coupés à une
    apostrophe recollés, pour les lettres de la configuration ([langues]
    lettres_apostrophe ; en breton « c'h »). lt-proc coupe un mot inconnu à
    l'apostrophe : « troc'hiñ » donne ^troc/*troc$^'/a<vpart>/…$^hiñ/*hiñ$.
    On reforme ^troc'hiñ/*troc'hiñ$ pour ne pas indexer ni gloser des
    morceaux sans sens."""
    brutes = RE_UNITE.findall(segment)
    lettres = [l.split("'", 1) for l in _reglage_facultatif("langues.lettres_apostrophe", [])]
    sortie, i = [], 0
    while i < len(brutes):
        morceaux = RE_SLASH.split(brutes[i])
        if (i + 2 < len(brutes) and len(morceaux) > 1 and morceaux[1].startswith("*")
                and RE_SLASH.split(brutes[i + 1])[0] == "'"
                and any(morceaux[0].lower().endswith(avant)
                        and RE_SLASH.split(brutes[i + 2])[0].lower().startswith(apres)
                        for avant, apres in lettres)):
            forme = morceaux[0] + "'" + RE_SLASH.split(brutes[i + 2])[0]
            sortie.append(f"{forme}/*{forme}")
            i += 3
            continue
        sortie.append(brutes[i])
        i += 1
    return sortie


def analyser_sortie(sortie, connus_seulement=False):
    """Transforme la sortie de lt-proc en liste de lemmes.
    ^benn/penn<n><m><sg>$  -> penn
    ^xyz/*xyz$             -> xyz (mot inconnu : forme de surface),
                              ou ignoré si connus_seulement
    """
    lemmes = []
    # RE_UNITE et non unites() : les lemmes doivent rester ceux de l'index BM25
    for unite in RE_UNITE.findall(sortie):
        morceaux = RE_SLASH.split(unite)
        surface, analyses = morceaux[0], morceaux[1:]
        if not analyses or analyses[0].startswith("*"):
            if connus_seulement:
                continue
            candidats = [surface]
        else:
            # première analyse ; les mots composés sont joints par « + »
            candidats = [m.split("<")[0] for m in analyses[0].split("+")]
        for c in candidats:
            c = c.replace("\\", "").lower()
            if RE_MOT.search(c):
                lemmes.append(c)
    return lemmes


def lemmatiser(textes, automorf, connus_seulement=False):
    """Lemmatise une liste de phrases. Un appel à lt-proc par lot ;
    l'option -z sépare les phrases par le caractère nul.
    connus_seulement : ne garder que les mots reconnus par l'analyseur breton
    (utile pour une question rédigée en français)."""
    if not automorf or not shutil.which("lt-proc"):
        return [lemmes_secours(t) for t in textes]
    resultats = []
    taille = reglage("apertium.lot")
    for i in range(0, len(textes), taille):
        lot = textes[i:i + taille]
        entree = "".join(
            CARACTERES_RESERVES.sub(r"\\\1", normaliser(t)) + "\0" for t in lot
        )
        sortie = subprocess.run(
            ["lt-proc", "-z", "-w", automorf],
            input=entree.encode("utf-8"), capture_output=True, check=True,
        ).stdout.decode("utf-8")
        segments = sortie.split("\0")[: len(lot)]
        segments += [""] * (len(lot) - len(segments))
        resultats.extend(analyser_sortie(s, connus_seulement) for s in segments)
    return resultats


# ---------------------------------------------------------------------------
# Démutation des mots inconnus d'Apertium
# ---------------------------------------------------------------------------
def analyser_mots(mots, automorf):
    """Analyse de mots isolés : {mot: [analyses]} ou {mot: None} si inconnu.
    Un seul appel à lt-proc pour toute la liste."""
    mots = sorted(set(mots))
    if not mots:
        return {}
    entree = "".join(CARACTERES_RESERVES.sub(r"\\\1", m) + "\0" for m in mots)
    sortie = subprocess.run(
        ["lt-proc", "-z", "-w", automorf],
        input=entree.encode("utf-8"), capture_output=True, check=True,
    ).stdout.decode("utf-8")
    segments = sortie.split("\0")[: len(mots)]
    segments += [""] * (len(mots) - len(segments))
    resultat = {}
    for mot, segment in zip(mots, segments):
        u = unites(segment)
        morceaux = RE_SLASH.split(u[0]) if len(u) == 1 else []
        connu = len(morceaux) >= 2 and not morceaux[1].startswith("*")
        resultat[mot] = morceaux[1:] if connu else None
    return resultat


def mots_inconnus(mots, automorf):
    """Sous-ensemble des mots (en minuscules) que l'analyseur ne connaît pas."""
    return {m for m, a in analyser_mots(mots, automorf).items() if a is None}


def inconnus_en_contexte(textes, automorf):
    """Mots que l'analyseur ne reconnaît pas DANS la phrase, pour chaque texte.
    Un mot inconnu isolé peut être connu en contexte, comme partie d'une
    expression de plusieurs mots : « doa » seul est inconnu, « he doa »
    (elle avait) ne l'est pas. Liste d'ensembles de formes en minuscules."""
    entree = "".join(CARACTERES_RESERVES.sub(r"\\\1", t) + "\0" for t in textes)
    sortie = subprocess.run(
        ["lt-proc", "-z", "-w", automorf],
        input=entree.encode("utf-8"), capture_output=True, check=True,
    ).stdout.decode("utf-8")
    segments = sortie.split("\0")[: len(textes)]
    segments += [""] * (len(textes) - len(segments))
    resultat = []
    for segment in segments:
        inconnus = set()
        for unite in unites(segment):
            morceaux = RE_SLASH.split(unite)
            if len(morceaux) >= 2 and morceaux[1].startswith("*"):
                inconnus.add(morceaux[0].replace("\\", "").lower())
        resultat.append(inconnus)
    return resultat


RE_ETIQUETTES = re.compile(r"<([^>]+)>")


def trouver_autobil(automorf):
    """Le dictionnaire bilingue compilé est rangé à côté de l'analyseur."""
    if not automorf:
        return None
    chemin = os.path.join(os.path.dirname(automorf), fichier_paire("autobil.bin"))
    return chemin if os.path.exists(chemin) else None


def analyses_detaillees(textes, automorf, inclure_inconnus=False):
    """Pour chaque phrase : liste de (forme, [analyses]) où chaque analyse vaut
    par exemple « morlu<n><m><sg> » ; les mots composés (d'ar = da + ar) ont
    des analyses jointes par « + ». Mots inconnus d'Apertium : ignorés, ou
    rendus comme (forme, None) si inclure_inconnus.
    Toutes les analyses sont gardées : un mot ambigu (zo = bezañ ou teiñ)
    ne doit pas être glosé au hasard."""
    entree = "".join(CARACTERES_RESERVES.sub(r"\\\1", normaliser(t)) + "\0" for t in textes)
    sortie = subprocess.run(
        ["lt-proc", "-z", "-w", automorf],
        input=entree.encode("utf-8"), capture_output=True, check=True,
    ).stdout.decode("utf-8")
    segments = sortie.split("\0")[: len(textes)]
    segments += [""] * (len(textes) - len(segments))
    resultats = []
    for segment in segments:
        mots = []
        for unite in unites(segment):
            morceaux = RE_SLASH.split(unite)
            forme, analyses = morceaux[0].replace("\\", ""), morceaux[1:]
            if not analyses or analyses[0].startswith("*"):
                if inclure_inconnus and RE_MOT.search(forme):
                    mots.append((forme, None))
                continue
            mots.append((forme, analyses))
        resultats.append(mots)
    return resultats


def analyses_glosables(analyses):
    """Analyses à gloser pour un mot, ou [] si le mot doit être ignoré :
    - mot composé (+) ou mot-outil (article, particule, bezañ…) ;
    - mot ambigu dont UNE des analyses est un mot-outil : sans désambiguïsation,
      on ne sait pas laquelle est la bonne (zo : bezañ ou teiñ ?)."""
    retenues = []
    for a in analyses:
        etiquettes = RE_ETIQUETTES.findall(a)
        if "+" in a or not etiquettes or etiquettes[0] not in CATEGORIES_GLOSEES:
            return []
        if a not in retenues:
            retenues.append(a)
    return retenues


def traduire_lemmes(analyses, autobil):
    """Dictionnaire bilingue : « morlu<n><m><sg> » -> « marine ».
    Une analyse par ligne, un seul appel à lt-proc -b."""
    uniques = sorted(set(analyses))
    if not uniques:
        return {}
    entree = "".join(f"^{a}$\n" for a in uniques)
    sortie = subprocess.run(
        ["lt-proc", "-b", autobil],
        input=entree.encode("utf-8"), capture_output=True, check=True,
    ).stdout.decode("utf-8")
    traductions = {}
    for unite in RE_UNITE.findall(sortie):
        morceaux = RE_SLASH.split(unite)
        source, cibles = morceaux[0], morceaux[1:]
        francais = []
        for c in cibles:
            if c.startswith("@") or not c:
                continue                       # @ : absent du dictionnaire bilingue
            mot = c.split("<")[0].replace("\\", "").replace("_", " ").replace("#", "")
            if mot and mot not in francais:
                francais.append(mot)
        if francais:
            traductions[source] = " / ".join(francais[:3])
    return traductions


def gloses(textes, automorf, autobil):
    """Pour chaque phrase, une ligne « vorlu = morlu (n. m.) -> marine ; … »."""
    if not automorf or not autobil or not shutil.which("lt-proc"):
        return [""] * len(textes)
    toutes = analyses_detaillees(textes, automorf)
    dico = traduire_lemmes(
        [a for mots in toutes for _, analyses in mots for a in analyses_glosables(analyses)],
        autobil,
    )
    lignes = []
    for mots in toutes:
        vus, morceaux = set(), []
        for forme, analyses in mots:
            if len(forme) < 2 or forme.lower() in vus:
                continue                       # « c » de c'est, doublons
            sens = []                          # une entrée par lemme distinct
            for a in analyses_glosables(analyses):
                etiquettes = RE_ETIQUETTES.findall(a)
                lemme = a.split("<")[0].replace("\\", "").replace("_", " ")
                categorie = CATEGORIES_GLOSEES[etiquettes[0]]
                if etiquettes[0] == "n" and len(etiquettes) > 1 and etiquettes[1] in ("m", "f"):
                    categorie += f" {etiquettes[1]}."
                entree = (lemme, categorie, dico.get(a, "?"))
                if entree not in sens:
                    sens.append(entree)
            if not sens:
                continue
            vus.add(forme.lower())
            texte = " ou ".join(f"{l} ({c}) -> {f}" for l, c, f in sens)
            if len(sens) == 1 and sens[0][0].lower() == forme.lower():
                morceaux.append(texte)
            else:
                morceaux.append(f"{forme} = {texte}")
        lignes.append(" ; ".join(morceaux))
    return lignes


def analyses_desambiguisees(textes, automorf):
    """Une seule analyse par mot : la chaîne d'Apertium jusqu'à l'étiqueteur,
    comme pour sa propre traduction (lt-proc | cg-proc | apertium-tagger).
    Renvoie None si cette chaîne n'est pas disponible."""
    dossier = os.path.dirname(automorf)
    rlx = os.path.join(dossier, fichier_paire("rlx.bin"))
    prob = os.path.join(dossier, fichier_paire("prob"))
    if not (os.path.exists(rlx) and os.path.exists(prob)
            and shutil.which("cg-proc") and shutil.which("apertium-tagger")):
        return None
    commande = (f"lt-proc -w {shlex.quote(automorf)} | cg-proc {shlex.quote(rlx)} "
                f"| apertium-tagger -g -p {shlex.quote(prob)}")
    resultats = []
    for texte in textes:                        # une phrase par appel : ~0,2 s chacune
        sortie = subprocess.run(
            ["bash", "-c", "set -o pipefail; " + commande],
            # saut de ligne final : sans lui, la chaîne perdait le dernier mot
            # d'une phrase sans ponctuation finale (« Perak Lingua Loci »)
            input=(CARACTERES_RESERVES.sub(r"\\\1", normaliser(texte)) + "\n").encode("utf-8"),
            capture_output=True, check=True, timeout=60,
        ).stdout.decode("utf-8")
        mots = []
        for unite in unites(sortie):
            morceaux = RE_SLASH.split(unite)
            forme = morceaux[0].replace("\\", "")
            analyse = morceaux[1] if len(morceaux) > 1 else "*"
            # étiquettes syntaxiques de cg-proc (<@+FMAINV>, <@SUBJ→>…) : elles
            # contiennent parfois « + » et faussent l'analyse et le dictionnaire
            analyse = RE_FONCTION_CG.sub("", analyse)
            if analyse.startswith("*"):
                if RE_MOT.search(forme):
                    mots.append((forme, None))
                continue
            mots.append((forme, [analyse]))
        resultats.append(mots)
    return resultats


RE_FONCTION_CG = re.compile(r"<@[^>]*>")


def traduction_apertium(textes):
    """Traduction automatique d'Apertium (br -> fr), une phrase par ligne (apertium -u :
    sans les marques * des mots inconnus). Renvoie des chaînes vides si
    Apertium n'est pas disponible."""
    if not shutil.which("apertium") or not textes or not apertium_configure():
        return [""] * len(textes)

    def appel(texte):
        return subprocess.run(
            ["apertium", "-u", reglage("apertium.paire")], input=texte.encode("utf-8"),
            capture_output=True, check=True, timeout=120,
        ).stdout.decode("utf-8")

    try:
        lignes = appel("\n".join(normaliser(t) for t in textes) + "\n").strip("\n").split("\n")
        if len(lignes) != len(textes):           # découpage perdu : une phrase à la fois
            lignes = [appel(normaliser(t)).strip() for t in textes]
        return [l.strip() for l in lignes]
    except (subprocess.SubprocessError, OSError) as e:
        print(f"(traduction Apertium indisponible : {e})", file=sys.stderr)
        return [""] * len(textes)
