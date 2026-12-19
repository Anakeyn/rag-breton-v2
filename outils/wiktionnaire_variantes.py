# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Propositions de variantes et de compléments tirées du Wiktionnaire en
français (extraction Wiktextract, https://kaikki.org/frwiktionary/Breton/),
à valider puis intégrer avec outils/complements/integrer_validations.py.

Deux sortes de propositions :
- variantes   : sens marqués « variante de » (alt-of) qui renvoient à une
                autre entrée : ad -> ejod (vannetais), heben -> eben ;
- complements : mots marqués d'un dialecte (trégorrois, vannetais, léonard,
                cornouaillais, goëlo) qui ont leur propre définition :
                kolo -> paille (léonard).

Ne sont proposés que les mots INCONNUS d'Apertium (une variante n'abîme donc
jamais un mot qu'Apertium lit déjà), et, pour les variantes, dont la forme
cible est connue d'Apertium ou de complements.tsv. Les formes mutées et
fléchies (form-of) sont laissées de côté : la démutation et Apertium s'en
chargent. Les mots déjà présents dans variantes.tsv ou complements.tsv ne
sont pas reproposés.

Le Wiktionnaire est sous licence CC BY-SA : chaque proposition garde la
source en remarque, qui devient le commentaire de la ligne de variantes.tsv.

Usage :
  python3 outils/wiktionnaire_variantes.py donnees/wiktionnaire/kaikki.org-dictionary-Breton.jsonl
  python3 outils/wiktionnaire_variantes.py fichier.jsonl --sortie a_valider_wiktionnaire.tsv
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from commun.apertium import mots_inconnus, normaliser, trouver_automorf  # noqa: E402
from commun.config import chemin_reglage, config_depuis_ligne_de_commande  # noqa: E402
from commun.textes import charger_complements  # noqa: E402

DIALECTES = {"trégorrois", "vannetais", "léonard", "cornouaillais", "goëlo"}
SOURCE = "Wiktionnaire (CC BY-SA)"
RE_FORME = re.compile(r"^[^\W\d_][\w'’ -]*$")


def cle(mot):
    return " ".join(normaliser(mot).replace("’", "'").lower().split())


def glose_courte(glose):
    """Première définition, sans exemples ni parenthèses longues, 80 car. au plus."""
    glose = re.sub(r"\s+", " ", glose).strip().rstrip(".")
    return glose if len(glose) <= 80 else glose[:77].rstrip() + "…"


def formes_de(chemin):
    """Formes (1re colonne) d'un fichier TSV comme variantes.tsv."""
    if not chemin or not os.path.exists(chemin):
        return set()
    with open(chemin, encoding="utf-8") as f:
        return {cle(l.split("\t")[0]) for l in f
                if "\t" in l and not l.lstrip().startswith("#")}


def lire(chemin):
    """(variantes, complements) candidats : listes de tuples."""
    variantes, complements = [], []
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            e = json.loads(ligne)
            mot = e.get("word", "")
            if not RE_FORME.match(mot) or mot.startswith("-"):
                continue                      # affixes (-er), sigles, nombres
            for s in e.get("senses", []):
                tags = set(s.get("tags", []))
                dialectes = sorted(t.lower() for t in s.get("raw_tags", []) + s.get("tags", [])
                                   if t.lower() in DIALECTES)
                gloses = s.get("glosses", [])
                glose = glose_courte(gloses[0]) if gloses else ""
                if "alt-of" in tags and s.get("alt_of"):
                    for cible in s["alt_of"]:
                        if cible.get("word") and RE_FORME.match(cible["word"]):
                            variantes.append((mot, cible["word"], dialectes, glose))
                elif dialectes and glose and "form-of" not in tags \
                        and not glose.lower().startswith(("variante", "forme ")):
                    complements.append((mot, glose, dialectes))
    return variantes, complements


def main():
    config_depuis_ligne_de_commande()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", help="fichier de configuration (défaut : breton.toml)")
    p.add_argument("jsonl", help="extraction Wiktextract du Wiktionnaire en français (breton)")
    p.add_argument("--sortie", default="a_valider_wiktionnaire.tsv")
    a = p.parse_args()

    automorf = trouver_automorf()
    if not automorf:
        sys.exit("Apertium est nécessaire pour trier les propositions.")
    complements = charger_complements(chemin_reglage("chemins.complements"))
    deja = set(complements) | formes_de(chemin_reglage("chemins.variantes"))

    variantes, nouveaux = lire(a.jsonl)
    print(f"Wiktionnaire : {len(variantes)} variantes et {len(nouveaux)} mots dialectaux candidats")

    sources = {cle(m) for m, *_ in variantes} | {cle(m) for m, *_ in nouveaux}
    cibles = {cle(c) for _, c, *_ in variantes}
    inconnus = mots_inconnus({m for m in sources | cibles if " " not in m}, automorf)

    lignes, vus = [], set()
    for mot, cible, dialectes, glose in variantes:
        m, c = cle(mot), cle(cible)
        if m in deja or m in vus or m == c or (" " not in m and m not in inconnus):
            continue
        if " " not in c and c in inconnus and c not in complements:
            continue                          # cible inconnue : la variante n'aiderait pas
        vus.add(m)
        remarque = "; ".join(filter(None, [SOURCE, ", ".join(dialectes), glose,
                                           "mot court : à vérifier" if len(m) <= 2 else ""]))
        lignes.append(("variantes", mot, cible, remarque))
    nb_variantes = len(lignes)
    for mot, glose, dialectes in nouveaux:
        m = cle(mot)
        if m in deja or m in vus or (" " not in m and m not in inconnus):
            continue
        vus.add(m)
        lignes.append(("complements", mot, glose, f"{SOURCE}; {', '.join(dialectes)}"))

    with open(a.sortie, "w", encoding="utf-8", newline="\n") as out:
        out.write("fichier\tbreton\tproposition\tvalide\tremarque\n")
        for fichier, breton, proposition, remarque in sorted(lignes, key=lambda l: (l[0], cle(l[1]))):
            out.write(f"{fichier}\t{breton}\t{proposition}\t\t{remarque}\n")
    print(f"{nb_variantes} variantes et {len(lignes) - nb_variantes} compléments proposés "
          f"(mots inconnus d'Apertium, absents de vos fichiers) -> {a.sortie}")


if __name__ == "__main__":
    main()
