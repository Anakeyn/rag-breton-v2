# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Diagnostic des mots inconnus de l'analyseur (Apertium) dans un ou plusieurs
textes, une phrase par ligne. Sans LLM, quelques secondes.

Pour chaque fichier : part des mots inconnus, et ce qu'il en reste une fois
retirés les noms propres probables (majuscule hors début de phrase), les
mots couverts par complements.tsv et ceux que la démutation ou l'orthographe
unifiée retrouve ; puis
les inconnus restants les plus fréquents, avec un exemple.

Ne pas remplir complements.tsv à partir d'un jeu de TEST (ARBRES, extraits 8
à 14 de Kontañ kaoz) : le test ne mesurerait plus rien. Le diagnostic sert à
savoir d'où vient l'écart ; les compléments se prennent dans le corpus.

Usage :
  python3 outils/diagnostic_inconnus.py tests/Autogramm/kenstur_br.txt tests/KontanKaoz/test8_kontan_br.txt
  python3 outils/diagnostic_inconnus.py fichier.txt --top 50
"""
import argparse
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from commun.apertium import RE_MOT, inconnus_en_contexte, normaliser, trouver_automorf  # noqa: E402
from commun.config import chemin_reglage, config_depuis_ligne_de_commande  # noqa: E402
from commun.paire import paire  # noqa: E402
from commun.textes import appliquer_variantes, charger_complements, charger_variantes  # noqa: E402


def diagnostic(chemin, automorf, complements, variantes, top):
    with open(chemin, encoding="utf-8") as f:
        phrases = [l.strip() for l in f if l.strip()]
    textes = [appliquer_variantes(p, variantes, paire().zones_protegees)[0] if variantes
              else normaliser(p) for p in phrases]
    inconnus = inconnus_en_contexte(textes, automorf)
    _, retrouves = paire().demuter_inconnus(
        textes, automorf, {c for c in complements if " " not in c})
    retrouves = {m.lower() for m in retrouves}

    total = 0
    compte = Counter()
    exemples = {}
    categories = Counter()
    for texte, inc in zip(textes, inconnus):
        mots = RE_MOT.findall(texte)
        total += len(mots)
        for i, mot in enumerate(mots):
            bas = mot.lower()
            if bas not in inc:
                continue
            if mot[:1].isupper() and i > 0:
                categories["nom propre probable"] += 1
            elif bas in complements:
                categories["couvert par complements.tsv"] += 1
            elif bas in retrouves:
                categories["rétabli (mutation, orthographe)"] += 1
            else:
                categories["reste inconnu"] += 1
                compte[bas] += 1
                exemples.setdefault(bas, texte)

    nb = sum(categories.values())
    print(f"\n=== {chemin}")
    print(f"{len(phrases)} phrases, {total} mots, {nb} inconnus d'Apertium "
          f"({100 * nb / max(total, 1):.1f} %)")
    for cat in ("nom propre probable", "couvert par complements.tsv",
                "rétabli (mutation, orthographe)", "reste inconnu"):
        n = categories[cat]
        print(f"  {cat:<30} {n:>5}  ({100 * n / max(total, 1):.1f} % des mots)")
    print(f"  {len(compte)} formes différentes restent inconnues ; les plus fréquentes :")
    for mot, n in compte.most_common(top):
        exemple = exemples[mot]
        if len(exemple) > 90:
            exemple = exemple[:87] + "…"
        print(f"    {n:>3}  {mot:<22} {exemple}")
    return total, categories


def main():
    config_depuis_ligne_de_commande()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", help="fichier de configuration (défaut : breton.toml)")
    p.add_argument("fichiers", nargs="+", help="textes, une phrase par ligne")
    p.add_argument("--top", type=int, default=30, help="inconnus les plus fréquents à afficher (30)")
    a = p.parse_args()

    automorf = trouver_automorf()
    if not automorf:
        sys.exit("Apertium est nécessaire pour ce diagnostic.")
    complements = charger_complements(chemin_reglage("chemins.complements"))
    variantes = charger_variantes(chemin_reglage("chemins.variantes"))
    resume = []
    for chemin in a.fichiers:
        total, categories = diagnostic(chemin, automorf, complements, variantes, a.top)
        resume.append((chemin, total, categories))

    if len(resume) > 1:
        print("\n=== Résumé (% des mots)")
        print(f"  {'fichier':<45} {'inconnus':>9} {'restants':>9}")
        for chemin, total, cat in resume:
            nb = sum(cat.values())
            print(f"  {os.path.basename(chemin):<45} {100 * nb / max(total, 1):>8.1f} "
                  f"{100 * cat['reste inconnu'] / max(total, 1):>8.1f}")


if __name__ == "__main__":
    main()
