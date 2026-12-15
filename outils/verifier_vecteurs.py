# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
verifier_vecteurs.py — le serveur d'embedding donne-t-il les mêmes vecteurs
que ceux de l'index ?

Recalcule les vecteurs de quelques phrases de l'index avec le serveur actuel
et les compare (cosinus) à ceux enregistrés. Utile après un changement de
serveur (LM Studio -> llama-server), de fichier GGUF ou de version.

    python3 outils/verifier_vecteurs.py            # 50 phrases tirées au hasard
    python3 outils/verifier_vecteurs.py -n 200

Lecture : cosinus minimal au-dessus de 0,999 = mêmes vecteurs, l'index reste
valable ; entre 0,99 et 0,999 = écarts de calcul sans effet sur la recherche ;
en dessous de 0,99 = modèle différent, recalculer les vecteurs.
"""

import argparse
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402
import requests  # noqa: E402

from commun.bge_m3 import embeddings, normaliser_vecteurs  # noqa: E402
from commun.config import (  # noqa: E402
    charger_phrases,
    chemin_reglage,
    chemins_vecteurs,
    config_depuis_ligne_de_commande,
    reglage,
)


def main():
    config_depuis_ligne_de_commande()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", default=None, metavar="FICHIER.toml")
    ap.add_argument("-n", type=int, default=50, help="nombre de phrases (défaut 50)")
    ap.add_argument("--index", default=chemin_reglage("chemins.index"))
    ap.add_argument("--serveur-embedding", default=reglage("serveurs.embedding"))
    ap.add_argument("--modele-embedding", default=reglage("modeles.embedding"))
    args = ap.parse_args()

    phrases = charger_phrases(args.index)
    npy, _ = chemins_vecteurs(args.index)
    if not os.path.exists(npy):
        sys.exit(f"Pas de vecteurs dans {args.index} (index par les mots seulement).")
    enregistres = np.load(npy, mmap_mode="r")
    choix = sorted(random.Random(42).sample(range(len(enregistres)), min(args.n, len(enregistres))))
    try:
        nouveaux = normaliser_vecteurs(embeddings([phrases[i]["br"] for i in choix], args))
    except requests.RequestException:
        sys.exit(f"Le serveur d'embedding ne répond pas ({args.serveur_embedding}).\n"
                 "Démarre-le : python3 demarrer_serveurs.py --seulement embedding")
    anciens = normaliser_vecteurs(np.asarray(enregistres[choix]))
    cos = np.sum(nouveaux * anciens, axis=1)
    print(f"{len(choix)} phrases : cosinus minimal {cos.min():.5f}, moyen {cos.mean():.5f}"
          .replace(".", ","))
    if cos.min() >= 0.999:
        print("Mêmes vecteurs : l'index reste valable.")
    elif cos.min() >= 0.99:
        print("Petits écarts de calcul, sans effet sur la recherche : l'index reste valable.")
    else:
        print("Vecteurs différents : recalculer les vecteurs "
              "(python3 rag_breton_preparation.py …).")


if __name__ == "__main__":
    main()
