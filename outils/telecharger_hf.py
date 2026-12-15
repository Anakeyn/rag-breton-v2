# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
telecharger_hf.py — paires breton–français de Hugging Face, au format de l'index
================================================================================

Télécharge des jeux de données de l'organisation Bretagne sur Hugging Face
(collection « BR - Traduction (propre) ») et les écrit au format
« breton<TAB>français », une paire par ligne, prêtes pour rag_breton_preparation.py.

    python3 outils/telecharger_hf.py                  # toutes les sources
    python3 outils/telecharger_hf.py cx_corpora gatitos
    python3 outils/telecharger_hf.py --liste          # sources et licences

Les fichiers vont dans donnees/dictionnaires/ (option --dossier pour un autre).
Le script retire les lignes vides, les doublons, les paires identiques dans les
deux langues et, pour les interfaces de logiciels, les raccourcis clavier (_ &)
et les chaînes techniques (%d, balises…). Si l'index existe, il compte aussi
les phrases bretonnes qu'il contient déjà (elles seront écartées à l'indexation).

Dépendances : requests et pyarrow (pip install pyarrow).

Sources volontairement écartées : Kontan_kaoz et ARBRES/Autogramm (jeux de
test de l'évaluation ; ARBRES est de plus sous licence non commerciale),
la Bible (traductions sous droits), OpenSubtitles (licence inconnue),
cronfa-cy-br-fr (français traduit par Google), KDE (alignement à nettoyer).
"""

import argparse
import importlib.util
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests  # noqa: E402

from commun.config import RACINE, charger_phrases, chemin_reglage  # noqa: E402
from preparation.corpus import cle_doublon  # noqa: E402

API_PARQUET = "https://datasets-server.huggingface.co/parquet"

# nom : dépôt Hugging Face, configuration, colonnes breton et français, licence
SOURCES = {
    "cx_corpora": {
        "depot": "Bretagne/cx-corpora-br", "config": "fr",
        "br": "target", "fr": "source",
        "licence": "CC BY-SA 4.0",
        "description": "traductions français -> breton publiées sur Wikipédia "
                       "avec Content Translation",
    },
    "wikimedia": {
        "depot": "Bretagne/wikimedia_br_fr", "config": "default",
        "br": "br", "fr": "fr",
        "licence": "CC BY-SA (textes Wikimedia, via OPUS)",
        "description": "paires breton–français de Wikimedia",
    },
    "gatitos": {
        "depot": "Bretagne/gatitos_br_fr_en", "config": "default",
        "br": "br", "fr": "fr",
        "licence": "CC BY 4.0",
        "description": "lexique GATITOS (mots et courtes expressions)",
    },
    "gnome": {
        "depot": "Bretagne/GNOME_br_fr", "config": "default",
        "br": "br", "fr": "fr", "logiciel": True,
        "licence": "GPL (traductions de GNOME, via OPUS)",
        "description": "interface des logiciels GNOME",
    },
    "ubuntu": {
        "depot": "Bretagne/Ubuntu_br_fr", "config": "default",
        "br": "br", "fr": "fr", "logiciel": True,
        "licence": "GPL (traductions d'Ubuntu, via OPUS)",
        "description": "interface des logiciels d'Ubuntu",
    },
}

RE_TECHNIQUE = re.compile(r"%[-+ #0-9.]*[a-zA-Z]|%\(|\{[\w.]*\}|<[^>]+>|\$\{|\\n")
RE_LETTRE = re.compile(r"[^\W\d_]")


def urls_parquet(source):
    """Adresses des fichiers Parquet (conversion automatique de Hugging Face)."""
    r = requests.get(API_PARQUET, params={"dataset": source["depot"]}, timeout=60)
    r.raise_for_status()
    donnees = r.json()
    fichiers = donnees.get("parquet_files", donnees) if isinstance(donnees, dict) else donnees
    urls = [f["url"] for f in fichiers
            if f.get("config") == source["config"] and f.get("split") == "train"]
    if not urls:
        configs = sorted({f.get("config") for f in fichiers})
        sys.exit(f"{source['depot']} : pas de fichier pour la configuration "
                 f"« {source['config']} » (configurations : {', '.join(configs)}).")
    return urls


def lire_paires(source):
    import pyarrow.parquet as pq
    paires = []
    for url in urls_parquet(source):
        r = requests.get(url, timeout=300)
        r.raise_for_status()
        table = pq.read_table(io.BytesIO(r.content))
        for col in (source["br"], source["fr"]):
            if col not in table.column_names:
                sys.exit(f"{source['depot']} : colonne « {col} » absente "
                         f"(colonnes : {', '.join(table.column_names)}).")
        paires += zip(table.column(source["br"]).to_pylist(),
                      table.column(source["fr"]).to_pylist())
    return paires


def propre(texte, logiciel):
    """Une ligne, espaces normalisés ; pour les logiciels, sans raccourcis clavier."""
    texte = " ".join((texte or "").split())
    if logiciel:
        texte = re.sub(r"_(?=\w)", "", texte).replace("&", "")
    return texte.strip()


def nettoyer(paires, logiciel):
    """Garde les paires utiles, sans doublon ; renvoie (paires, motifs de rejet)."""
    gardees, vues = [], set()
    rejets = {"vide": 0, "identique": 0, "technique": 0, "doublon": 0}
    for br, fr in paires:
        br, fr = propre(br, logiciel), propre(fr, logiciel)
        if not br or not fr or not RE_LETTRE.search(br):
            rejets["vide"] += 1
        elif cle_doublon(br) == cle_doublon(fr):
            rejets["identique"] += 1
        elif logiciel and (RE_TECHNIQUE.search(br) or RE_TECHNIQUE.search(fr)):
            rejets["technique"] += 1
        elif (cle_doublon(br), cle_doublon(fr)) in vues:
            rejets["doublon"] += 1
        else:
            vues.add((cle_doublon(br), cle_doublon(fr)))
            gardees.append((br, fr))
    return gardees, rejets


def deja_dans_index(index):
    try:
        return {cle_doublon(p["br"]) for p in charger_phrases(index)}
    except SystemExit:
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("sources", nargs="*", metavar="SOURCE",
                    help=f"parmi : {', '.join(SOURCES)} (défaut : toutes)")
    ap.add_argument("--dossier", default=os.path.join(RACINE, "donnees", "dictionnaires"),
                    help="dossier des fichiers produits (défaut : donnees/dictionnaires)")
    ap.add_argument("--index", default=chemin_reglage("chemins.index"),
                    help="index à comparer, pour compter ce qu'il contient déjà")
    ap.add_argument("--liste", action="store_true", help="afficher les sources et leurs licences")
    args = ap.parse_args()

    inconnues = [n for n in args.sources if n not in SOURCES]
    if inconnues:
        ap.error(f"source inconnue : {', '.join(inconnues)} (parmi : {', '.join(SOURCES)})")
    if args.liste:
        for nom, s in SOURCES.items():
            print(f"{nom:11} {s['description']}\n            {s['depot']} — {s['licence']}")
        return
    if importlib.util.find_spec("pyarrow") is None:
        sys.exit("pyarrow manque : pip install pyarrow")

    os.makedirs(args.dossier, exist_ok=True)
    connues = deja_dans_index(args.index)
    produits = []
    for nom in args.sources or list(SOURCES):
        s = SOURCES[nom]
        print(f"{nom} : téléchargement de {s['depot']}…")
        try:
            brutes = lire_paires(s)
        except requests.RequestException as e:
            print(f"  échec du téléchargement : {e}", file=sys.stderr)
            continue
        paires, rejets = nettoyer(brutes, s.get("logiciel", False))
        fichier = os.path.join(args.dossier, f"hf_{nom}_br_fr.tsv")
        with open(fichier, "w", encoding="utf-8") as f:
            f.writelines(f"{br}\t{fr}\n" for br, fr in paires)
        ecartees = ", ".join(f"{n} {m}" for m, n in rejets.items() if n) or "aucune"
        print(f"  {len(brutes)} lues, {len(paires)} gardées (écartées : {ecartees})")
        if connues is not None:
            nouvelles = sum(cle_doublon(br) not in connues for br, _ in paires)
            print(f"  {nouvelles} phrases bretonnes absentes de l'index")
        print(f"  -> {fichier}  [{s['licence']}]")
        produits.append(os.path.relpath(fichier))
    if produits:
        print("\nÀ ajouter à la fin de la liste des fichiers de rag_breton_preparation.py :\n  "
              + " ".join(produits))


if __name__ == "__main__":
    main()
