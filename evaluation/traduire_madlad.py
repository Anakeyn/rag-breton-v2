# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Traduit un fichier breton ligne à ligne avec MADLAD-400 (Google, Apache 2.0),
un modèle de traduction multilingue, en gardant une traduction par ligne.

    python3 traduire_madlad.py google/madlad400-3b-mt t67_br.txt madlad.txt
    python3 traduire_madlad.py ~/modeles/madlad400-3b-mt t67_br.txt madlad.txt

Le modèle est un nom Hugging Face ou un dossier déjà téléchargé. Le 3B occupe
environ 12 Go de mémoire vive : arrêter d'abord le modèle de chat. À lancer
dans l'environnement où sont torch et transformers (~/venv-grobol).

Avant le texte, le script traduit une phrase anglaise : si le résultat n'est
pas du français correct, le modèle est mal chargé et les scores ne vaudraient
rien. Décodage comme traduire_m2m100.py : faisceau de 5, sans tirage.

Options : --max N (N premières lignes seulement), --faisceau N, --lot N.
La sortie est écrite au fur et à mesure.
"""

import argparse
import os
import sys
import time

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

TEMOIN = "The weather is nice today and the children are playing in the garden."


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modele")
    ap.add_argument("entree")
    ap.add_argument("sortie")
    ap.add_argument("--cible", default="fr")
    ap.add_argument("--max", type=int, default=0)
    ap.add_argument("--faisceau", type=int, default=5)
    ap.add_argument("--lot", type=int, default=4)
    args = ap.parse_args()
    with open(args.entree, encoding="utf-8") as f:
        lignes = [l.rstrip("\n") for l in f]
    if args.max:
        lignes = lignes[:args.max]
    modele = os.path.expanduser(args.modele)
    tok = AutoTokenizer.from_pretrained(modele)
    prefixe = f"<2{args.cible}>"
    if tok.convert_tokens_to_ids(prefixe) in (None, tok.unk_token_id):
        sys.exit(f"Le modèle ne connaît pas la langue cible {prefixe}.")
    t0 = time.monotonic()
    mod = AutoModelForSeq2SeqLM.from_pretrained(modele, dtype=torch.float32).eval()
    print(f"Modèle chargé en {time.monotonic() - t0:.0f} s, calcul sur : cpu", file=sys.stderr)

    def traduire(lot):
        entrees = tok([f"{prefixe} {t}" for t in lot], return_tensors="pt", padding=True,
                      truncation=True, max_length=256)
        with torch.no_grad():
            sorties = mod.generate(input_ids=entrees["input_ids"],
                                   attention_mask=entrees["attention_mask"],
                                   num_beams=args.faisceau, do_sample=False,
                                   max_new_tokens=256)
        return [" ".join(t.split()) for t in tok.batch_decode(sorties, skip_special_tokens=True)]

    print(f"Témoin : {TEMOIN}\n      → {traduire([TEMOIN])[0]}", file=sys.stderr, flush=True)
    t0, faites = time.monotonic(), 0
    with open(args.sortie, "w", encoding="utf-8") as f:
        for i in range(0, len(lignes), args.lot):
            for t in traduire(lignes[i:i + args.lot]):
                f.write(t + "\n")
                faites += 1
            f.flush()
            print(f"\r{faites}/{len(lignes)}", end="", file=sys.stderr, flush=True)
    s = time.monotonic() - t0
    print(f"\n{faites} lignes en {s:.0f} s ({s / max(1, faites):.1f} s par ligne) → {args.sortie}",
          file=sys.stderr)


if __name__ == "__main__":
    main()
