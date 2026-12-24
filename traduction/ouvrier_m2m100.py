# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Traducteur m2m100 (Grobol, Kellag) lancé dans un processus à part.

Ce fichier n'importe rien du projet : il peut donc tourner dans un autre
environnement Python, celui où torch et transformers sont installés
(réglage [m2m100] python). traduction/m2m100.py le lance ; on ne l'appelle pas
à la main.

Entrée standard : {"modele", "source", "cible", "lot", "textes"} en JSON.
Sortie standard : une ligne JSON par traduction, dans l'ordre.

Même décodage que evaluation/traduire_m2m100.py : faisceau de 5, sans tirage
au sort, le même texte donne donc toujours la même traduction.
"""

import json
import sys
import time


def charger(classe, modele):
    """D'abord la copie déjà téléchargée, sans toucher au réseau ; sinon Hugging Face."""
    try:
        return classe.from_pretrained(modele, local_files_only=True)
    except (OSError, ValueError):
        print(f"(téléchargement de {modele}, la première fois seulement…)",
              file=sys.stderr, flush=True)
        return classe.from_pretrained(modele)


def main():
    demande = json.load(sys.stdin)
    try:
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    except ImportError as e:
        sys.exit(f"Il manque une bibliothèque dans cet environnement ({sys.executable}) : {e}\n"
                 "Installe-la avec : pip install torch transformers sentencepiece")
    t0 = time.monotonic()
    tok = charger(AutoTokenizer, demande["modele"])
    mod = charger(AutoModelForSeq2SeqLM, demande["modele"])
    # la carte n'est utilisée que si ce PyTorch a été compilé pour elle
    appareil = "cpu"
    if torch.cuda.is_available():
        majeur, mineur = torch.cuda.get_device_capability(0)
        if f"sm_{majeur}{mineur}" in torch.cuda.get_arch_list():
            appareil = "cuda"
    mod.to(appareil).eval()
    mod.generation_config.max_length = None      # max_new_tokens suffit
    tok.src_lang = demande["source"]
    debut_cible = tok.get_lang_id(demande["cible"])
    print(f"(modèle chargé en {time.monotonic() - t0:.0f} s, calcul sur : {appareil})",
          file=sys.stderr, flush=True)
    textes, lot = demande["textes"], max(1, demande["lot"])
    for i in range(0, len(textes), lot):
        entrees = tok(textes[i:i + lot], return_tensors="pt", padding=True,
                      truncation=True, max_length=256).to(appareil)
        with torch.no_grad():
            sorties = mod.generate(**entrees, forced_bos_token_id=debut_cible,
                                   num_beams=5, do_sample=False, max_new_tokens=256)
        for t in tok.batch_decode(sorties, skip_special_tokens=True):
            print(json.dumps(" ".join(t.split())), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, BrokenPipeError):
        sys.exit(1)
