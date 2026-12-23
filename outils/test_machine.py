#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
test_machine.py — mesurer rag-breton-v2 sur une machine
=======================================================

Relève le matériel, la vitesse du modèle (lecture et génération), la durée
d'une traduction complète et la mémoire occupée, puis écrit un rapport.
Le serveur de chat doit déjà tourner (demarrer_serveurs.py --seulement chat).

  python3 outils/test_machine.py --config breton-cpu.toml
  python3 outils/test_machine.py --config breton-cpu.toml --texte extrait8.br.txt
"""

import argparse
import os
import subprocess
import sys
import threading
import time
import tomllib

import requests

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHRASES = """Demat d'an holl.
Brav eo an amzer hiziv.
Emaon o teskiñ brezhoneg e Douarnenez.
Warc'hoazh ez aimp da Gemper gant an tren.
Ur sal-glas ? Sal-glas ar brezhoneg !"""


def lire(chemin):
    try:
        with open(chemin, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def meminfo():
    """Valeurs de /proc/meminfo, en Mo."""
    return {l.split(":")[0]: int(l.split()[1]) / 1024
            for l in lire("/proc/meminfo").splitlines() if l.endswith("kB")}


def swap_echange():
    """Pages échangées avec le disque depuis le démarrage (lues, écrites)."""
    v = dict(l.split() for l in lire("/proc/vmstat").splitlines())
    return int(v.get("pswpin", 0)), int(v.get("pswpout", 0))


def materiel():
    cpu = lire("/proc/cpuinfo").splitlines()
    champ = lambda n: next((l.split(":", 1)[1].strip() for l in cpu if l.startswith(n)), "?")
    drapeaux = set(champ("flags").split())
    noms = [l.split("=", 1)[1].strip('"') for l in lire("/etc/os-release").splitlines()
            if l.startswith("PRETTY_NAME=")]
    jeux = [j for j in ("sse4_2", "avx", "f16c", "fma", "avx2") if j in drapeaux]
    return {
        "Processeur": f"{champ('model name')} ({champ('cpu cores')} cœurs, {os.cpu_count()} fils)",
        "Instructions": ", ".join(jeux) or "aucune des attendues",
        "Mémoire": f"{meminfo().get('MemTotal', 0) / 1024:.1f} Go",
        "Système": noms[0] if noms else "?",
        "Python": sys.version.split()[0],
    }


class Memoire(threading.Thread):
    """Relève chaque seconde la mémoire disponible la plus basse."""

    def __init__(self):
        super().__init__(daemon=True)
        self.mini, self.fin = float("inf"), threading.Event()

    def run(self):
        while True:
            self.mini = min(self.mini, meminfo().get("MemAvailable", float("inf")))
            if self.fin.wait(1):
                return


def main():
    ap = argparse.ArgumentParser(description="Mesurer rag-breton-v2 sur cette machine")
    ap.add_argument("--config", default="breton.toml")
    ap.add_argument("--texte", help="texte breton à traduire, une phrase par ligne "
                                    "(défaut : cinq phrases simples)")
    ap.add_argument("--par-lots", type=int, default=5)
    ap.add_argument("--rapport", default="rapport_machine.md")
    args = ap.parse_args()
    config = os.path.abspath(args.config)
    with open(config, "rb") as f:
        reglages = tomllib.load(f)
    url = reglages["serveurs"]["chat"]
    texte = lire(args.texte).strip() if args.texte else PHRASES
    if not texte:
        sys.exit(f"Texte vide ou introuvable : {args.texte}")
    try:
        modele = requests.get(f"{url}/models", timeout=10).json()["data"][0]["id"]
    except (requests.RequestException, ValueError, KeyError, IndexError):
        sys.exit(f"Le serveur de chat ne répond pas ({url}). Lancez d'abord :\n"
                 f"  python3 demarrer_serveurs.py --config {args.config} --seulement chat")

    avant, memoire = swap_echange(), Memoire()
    memoire.start()
    # 1. vitesse brute : la vraie consigne à lire, 64 tokens à écrire
    print("1/2 vitesse du modèle…", flush=True)
    t = requests.post(f"{url}/chat/completions", timeout=(30, 3600), json={
        "model": modele, "max_tokens": 64, "temperature": 0, "cache_prompt": False,
        "messages": [{"role": "user", "content": reglages["consignes"]["legende_mixte"]
                      + "\n\nRésume cette consigne en français."}]})
    t.raise_for_status()
    t = t.json().get("timings", {})
    # 2. traduction complète, comme en usage réel
    lignes = [l for l in texte.splitlines() if l.strip()]
    print(f"2/2 traduction de {len(lignes)} lignes…", flush=True)
    debut = time.monotonic()
    r = subprocess.run([sys.executable, os.path.join(RACINE, "rag_breton.py"),
                        "--config", config, "phrase", "\n".join(lignes),
                        "--par-lots", str(args.par_lots), "--delai", "3600"],
                       cwd=RACINE, stdout=subprocess.PIPE, text=True)
    duree = time.monotonic() - debut
    memoire.fin.set()
    memoire.join()
    apres = swap_echange()

    resultats = materiel() | {
        "Modèle": modele,
        "Lecture": f"{t.get('prompt_per_second', 0):.1f} tokens/s",
        "Génération": f"{t.get('predicted_per_second', 0):.1f} tokens/s",
        "Traduction": f"{len(lignes)} lignes en {duree:.0f} s "
                      f"({duree / len(lignes):.1f} s par ligne)",
        "Mémoire disponible au plus bas": f"{memoire.mini / 1024:.1f} Go",
        "Échanges avec le disque (swap)":
            f"{(apres[0] - avant[0] + apres[1] - avant[1]) * os.sysconf('SC_PAGE_SIZE') / 2**20:.0f} Mo",
    }
    if r.returncode:
        resultats["ATTENTION"] = f"la traduction a échoué (code {r.returncode})"
    tableau = "| Mesure | Valeur |\n|---|---|\n" + "".join(
        f"| {k} | {v} |\n" for k, v in resultats.items())
    with open(args.rapport, "w", encoding="utf-8") as f:
        f.write(f"# Test de rag-breton-v2\n\n{tableau}\n## Sortie\n\n```\n{r.stdout.strip()}\n```\n")
    print(f"\n{tableau}\nRapport complet : {args.rapport}")
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
