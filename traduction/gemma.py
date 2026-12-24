# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Anakeyn – Pierre Rouarch
"""
Dialogue avec le modèle de chat (Qwen, Gemma…) servi par llama-server : prompts, contexte
envoyé (mot à mot français, sans breton), réponse au fil de l'eau et timing.
"""

import json
import re
import subprocess
import sys
import time

import requests

from commun.apertium import RE_MOT, gloses, normaliser, traduction_apertium, trouver_autobil
from commun.config import charger_phrases, consigne, duree, reglage
from commun.paire import paire
from commun.textes import appliquer_variantes, charger_complements, charger_variantes
from traduction.memoire import chercher
from traduction.recherche import recherche_hybride


# Les consignes (prompts) sont dans le fichier de configuration (breton.toml,
# section [consignes]).


def verifier_serveur(args):
    """Arrête proprement si le serveur du modèle de chat ne répond pas."""
    try:
        requests.get(f"{args.serveur}/models", timeout=10).raise_for_status()
    except requests.RequestException:
        sys.exit(
            f"Le serveur du modèle de chat ne répond pas ({args.serveur}).\n"
            "Démarre-le : python3 demarrer_serveurs.py\n"
            "(« python3 demarrer_serveurs.py --etat » pour vérifier)."
        )


def modele_chat(args):
    if args.modele_chat:
        return args.modele_chat
    if reglage("modeles.chat"):
        return reglage("modeles.chat")
    modeles = requests.get(f"{args.serveur}/models", timeout=30).json()["data"]
    chats = [m["id"] for m in modeles if "embed" not in m["id"].lower()]
    if not chats:
        sys.exit(f"Aucun modèle de chat sur le serveur {args.serveur}.")
    return chats[0]


def contexte(phrases, indices, args, automorf, debut=1):
    """Bloc « Documents » envoyé au LLM : phrases exactes + aides Apertium.
    debut : numéro du premier document (traitement par lots)."""
    textes = [phrases[i]["br"] for i in indices]
    # graphies dialectales ou anciennes ramenées au breton unifié (variantes.tsv)
    variantes = charger_variantes(getattr(args, "variantes", None))
    remplacements = [[] for _ in textes]
    if variantes:
        resultats = [appliquer_variantes(t, variantes, paire().zones_protegees) for t in textes]
        textes = [t for t, _ in resultats]
        remplacements = [r for _, r in resultats]
    sources = list(textes)          # phrases montrées au LLM en mode mixte (avant démutation)
    complements = charger_complements(getattr(args, "complements", None))
    # mots inconnus d'Apertium dont la forme non mutée est connue d'Apertium ou
    # de complements.tsv : zivoull -> divoull, c'hevelloù -> kevelloù
    demutes = [[] for _ in textes]
    if automorf and not args.sans_gloses:
        try:
            textes, trouves = paire().demuter_inconnus(
                textes, automorf, {c for c in complements if " " not in c})
            for k, t in enumerate(textes):
                mots = {m.lower() for m in RE_MOT.findall(t)}
                demutes[k] = [f"{m} → {c}" for m, c in sorted(trouves.items()) if c in mots]
        except (subprocess.SubprocessError, OSError) as e:
            print(f"(démutation des mots inconnus indisponible : {e})", file=sys.stderr)
    complete = getattr(args, "explique", False)       # --explique : analyse mot à mot
    if args.sans_gloses or not automorf:
        lignes_gloses = [""] * len(textes)
        traductions = [""] * len(textes)
        complete = False
    else:
        try:
            if complete:
                lignes_gloses = paire().analyse_complete(
                    textes, automorf, trouver_autobil(automorf),
                    complements,
                    paire().charger_toponymes(getattr(args, "toponymes", None), getattr(args, "commune", None)))
            else:
                lignes_gloses = gloses(textes, automorf, trouver_autobil(automorf))
            if complete:
                for g, r, d in zip(lignes_gloses, remplacements, demutes):
                    if d:
                        g["lignes"] = (f"FORMES RÉTABLIES (mots inconnus d'Apertium) : {', '.join(d)}\n"
                                       + g["lignes"])
                    if r:
                        g["lignes"] = f"VARIANTES (variantes.tsv) : {', '.join(r)}\n" + g["lignes"]
        except (subprocess.SubprocessError, OSError) as e:
            print(f"(gloses indisponibles : {e})", file=sys.stderr)
            lignes_gloses = [""] * len(textes)
            complete = False
        # pas de traduction automatique si le corpus fournit déjà la traduction
        a_traduire = [k for k, i in enumerate(indices) if not phrases[i]["fr"]]
        traductions = [""] * len(textes)
        for k, t in zip(a_traduire, traduction_apertium([textes[k] for k in a_traduire])):
            traductions[k] = t
    memoire = None
    mixte = getattr(args, "mixte", False)
    if complete and getattr(args, "memoire", False):
        # mode mixte : exemples montrés en breton (le modèle voit déjà la phrase source)
        memoire = aides_memoire(sources if mixte else textes, lignes_gloses, args, automorf,
                                breton=mixte)
    blocs = []
    if complete:
        # --explique : le LLM ne voit AUCUN breton, seulement du français
        # (ses fausses « connaissances » du breton l'emportaient sur l'analyse).
        # --mixte : il voit aussi la phrase bretonne, le mot à mot gardant le dernier mot.
        for r, (i, g, t, s) in enumerate(zip(indices, lignes_gloses, traductions, sources), start=debut):
            bloc = (f"[{r}] Breton : {s}\n    Mot à mot : {g['mot_a_mot']}" if mixte
                    else f"[{r}] Mot à mot : {g['mot_a_mot']}")
            if phrases[i]["fr"]:
                bloc += f"\n    Traduction du corpus : {phrases[i]['fr']}"
            if t:
                bloc += f"\n    Traduction automatique : {t}"
            if phrases[i].get("brouillon"):         # --brouillon : traduction du modèle m2m100
                bloc += f"\n    Traduction neuronale : {phrases[i]['brouillon']}"
            if g["notes"]:
                bloc += "\n    Notes : " + " ".join(g["notes"])
            if memoire:
                bloc += memoire[r - debut]
            blocs.append(bloc)
        legende = (consigne("legende_mixte" if mixte else "legende_mot_a_mot")
                   + (consigne("legende_brouillon")
                      if any(phrases[i].get("brouillon") for i in indices) else "")
                   + (consigne("legende_memoire_mixte" if mixte else "legende_memoire")
                      if memoire else ""))
        if getattr(args, "mesurer_contexte", False):
            parts = {"phrases + mot à mot": 0, "traduction auto": 0, "brouillon": 0,
                     "notes": 0, "exemples": 0}
            for b in blocs:
                for l in b.split("\n"):
                    s = l.strip()
                    if s.startswith("Traduction automatique"):
                        parts["traduction auto"] += len(l)
                    elif s.startswith("Traduction neuronale"):
                        parts["brouillon"] += len(l)
                    elif s.startswith("Notes"):
                        parts["notes"] += len(l)
                    elif (s.startswith("Exemple") or s.startswith("- ")
                          or s.startswith("Traduction humaine")):
                        parts["exemples"] += len(l)
                    else:
                        parts["phrases + mot à mot"] += len(l)
            total = sum(parts.values()) or 1
            print("(contexte : " + ", ".join(
                f"{k} {100 * v // total} %" for k, v in parts.items()) + ")",
                file=sys.stderr)
        return legende + "\n" + "\n".join(blocs), lignes_gloses
    for r, (i, g, t) in enumerate(zip(indices, lignes_gloses, traductions), start=debut):
        bloc = f"[{r}] {phrases[i]['br']}"
        if phrases[i]["fr"]:
            bloc += f"\n    Traduction (corpus) : {phrases[i]['fr']}"
        if t:
            bloc += f"\n    Apertium : {t}"
        if g:
            bloc += f"\n    Gloses : {g}"
        blocs.append(bloc)
    return "\n".join(blocs), None


# Mode direct : sans analyse Apertium, le modèle voit la phrase source et des
# exemples traduits par un humain, tirés de l'index par la recherche hybride
# (le RAG de traduction classique). Mode obligé pour une paire sans Apertium ;
# avec --direct, pour comparer les deux modes sur la même paire.
EXEMPLES_DIRECT = 4         # exemples par phrase, sauf --exemples
CANDIDATS_DIRECT = 40       # résultats de la recherche parmi lesquels on les choisit
MOTS_MAX_EXEMPLE = 30       # exemples trop longs écartés (contexte plus court)
_INDEX_DIRECT = {}


def exemples_direct(texte, args, automorf, exclure=None):
    """Paires source–cible de l'index les plus proches de texte (recherche
    hybride : BM25 et, s'il y a des vecteurs, bge-m3). exclure : phrase à ne
    jamais prendre comme exemple (la phrase à traduire elle-même)."""
    if args.index not in _INDEX_DIRECT:
        _INDEX_DIRECT[args.index] = charger_phrases(args.index)
    index = _INDEX_DIRECT[args.index]
    k = args.exemples if args.exemples is not None else EXEMPLES_DIRECT
    if k <= 0:
        return []
    choisis = []
    vus = {normaliser(exclure).strip().lower()} if exclure else set()
    for i in recherche_hybride(index, texte, CANDIDATS_DIRECT, args, automorf):
        p = index[i]
        cle = normaliser(p["br"]).strip().lower()
        if p.get("fr") and len(p["br"].split()) <= MOTS_MAX_EXEMPLE and cle not in vus:
            vus.add(cle)
            choisis.append(p)
            if len(choisis) == k:
                break
    return choisis


def contexte_direct(phrases, indices, args, automorf, debut=1):
    """Bloc « Documents » du mode direct : chaque phrase source, suivie
    d'exemples traduits par un humain. Renvoie aussi, pour l'affichage et les
    fiches, une « analyse » par phrase (lignes EXEMPLE, mot à mot vide)."""
    textes = [phrases[i]["br"] for i in indices]
    variantes = charger_variantes(getattr(args, "variantes", None))
    remplacements = [[] for _ in textes]
    if variantes:
        resultats = [appliquer_variantes(t, variantes, paire().zones_protegees) for t in textes]
        textes = [t for t, _ in resultats]
        remplacements = [r for _, r in resultats]
    if not getattr(args, "_index_annonce", False):
        args._index_annonce = True
        print("(mode direct : exemples cherchés dans l'index…)", file=sys.stderr, flush=True)
    blocs, analyses = [], []
    for r, (texte, rempl) in enumerate(zip(textes, remplacements), start=debut):
        exemples = exemples_direct(texte, args, automorf)
        bloc = f"[{r}] {texte}"
        if exemples:
            bloc += "\n    Exemples (ne pas traduire) :" + "".join(
                f"\n      - {e['br']}\n        Traduction humaine : {e['fr']}" for e in exemples)
        blocs.append(bloc)
        lignes = ([f"VARIANTES (variantes.tsv) : {', '.join(rempl)}"] if rempl else []) + [
            f"EXEMPLE : {e['br']}  →  {e['fr']}" for e in exemples]
        analyses.append({"lignes": "\n".join(lignes), "mot_a_mot": "", "notes": []})
    return consigne("legende_direct") + "\n" + "\n".join(blocs), analyses


def aides_memoire(textes, analyses, args, automorf, breton=False):
    """Texte ajouté à chaque document : exemples traduits par un humain, sous
    forme de mot à mot (mode habituel : le modèle ne voit pas de breton) ou en
    breton (breton=True, mode mixte). Ajoute aussi des lignes « MÉMOIRE » à
    l'analyse affichée pour l'utilisateur."""
    trouves = chercher(textes, [a["mot_a_mot"] for a in analyses], args, automorf)
    if trouves is None:
        print("(--memoire : aucune phrase traduite dans l'index ; indexe par exemple "
              "ofis_br_fr.tsv avec rag_breton_preparation.py)", file=sys.stderr)
        return None
    # jamais la phrase à traduire elle-même comme exemple (corpus de test indexé
    # par mégarde : la mesure serait faussée)
    def meme(e, texte):
        return normaliser(e["br"]).strip().lower() == normaliser(texte).strip().lower()
    if breton:
        # mode mixte : exemples proches pris par la recherche hybride (BM25 et
        # bge-m3), comme en mode direct ; le filtre de Jaccard de la mémoire
        # n'en trouvait que pour quelques phrases (4 sur 98 dans Kontañ kaoz 6–7)
        trouves = [(exemples_direct(t, args, automorf, exclure=t), inconnus)
                   for t, (_, inconnus) in zip(textes, trouves)]
    trouves = [([e for e in proches if not meme(e, t)],
                {m: e for m, e in inconnus.items()
                 if not meme(e, t) and e["br"] not in {p["br"] for p in proches}})
               for t, (proches, inconnus) in zip(textes, trouves)]
    mam = {}
    if not breton:
        # mot à mot des exemples, en une seule analyse
        exemples = [e for proches, inconnus in trouves for e in proches + list(inconnus.values())]
        if exemples:
            textes_ex = list(dict.fromkeys(e["br"] for e in exemples))
            res = paire().analyse_complete(textes_ex, automorf, trouver_autobil(automorf),
                                   charger_complements(getattr(args, "complements", None)),
                                   paire().charger_toponymes(getattr(args, "toponymes", None), getattr(args, "commune", None)))
            mam = {t: a["mot_a_mot"] for t, a in zip(textes_ex, res)}

    def forme(e):
        return f"Breton : {e['br']}" if breton else f"Mot à mot : {mam[e['br']]}"
    ajouts = []
    for a, (proches, inconnus) in zip(analyses, trouves):
        texte, affichage = "", []
        if proches:
            texte += "\n    Exemples (ne pas traduire) :"
            for e in proches:
                texte += f"\n      - {forme(e)}\n        Traduction humaine : {e['fr']}"
                affichage.append(f"MÉMOIRE : {e['br']}  →  {e['fr']}")
        for mot, e in inconnus.items():
            texte += (f"\n    Exemple pour «{mot}» (ne pas traduire) : {forme(e)}"
                      f"\n        Traduction humaine : {e['fr']}")
            affichage.append(f"MÉMOIRE «{mot}» : {e['br']}  →  {e['fr']}")
        if affichage:
            a["lignes"] += "\n" + "\n".join(affichage)
        ajouts.append(texte)
    return ajouts


def generer(question, documents, args, mesures=None):
    """Réponse du modèle en streaming : le texte s'affiche au fur et à mesure.
    Pas de limite globale de durée ; on n'abandonne que si le serveur reste
    muet plus de --delai secondes d'affilée (lecture du prompt comprise).
    La « réflexion » des modèles qui raisonnent (Qwen, Gemma 4…) est signalée par un
    compteur, ou affichée avec --voir-reflexion."""
    corps = {
        "model": modele_chat(args),
        "temperature": args.temperature,
        "stream": True,
        "messages": [
            {"role": "system", "content": consigne("systeme_direct") if getattr(args, "direct", False)
             else consigne("systeme_mot_a_mot") if getattr(args, "explique", False)
             else consigne("systeme")},
            {"role": "user", "content": f"Documents :\n{documents}\n\nQuestion : {question}"},
        ],
    }
    if args.max_tokens:
        corps["max_tokens"] = args.max_tokens
    graine = getattr(args, "graine", -1)
    if graine is not None and graine >= 0:     # tirage reproductible (llama-server)
        corps["seed"] = graine
    corps["stream_options"] = {"include_usage": True}   # nombre de tokens en fin de flux
    mesures = {} if mesures is None else mesures
    t_envoi = time.monotonic()
    t_premier = t_reponse = None
    if not getattr(args, "_discret", False):
        print(f"(modèle : {corps['model']} ; lecture du contexte, la réponse s'affichera ensuite…)",
              file=sys.stderr, flush=True)
    texte, reflexion = [], 0
    try:
        with requests.post(f"{args.serveur}/chat/completions", json=corps, stream=True,
                           timeout=(30, args.delai)) as r:
            r.raise_for_status()
            r.encoding = "utf-8"                # sinon les accents arrivent abîmés
            for ligne in r.iter_lines(chunk_size=1, decode_unicode=True):
                if not ligne or not ligne.startswith("data:"):
                    continue
                donnees = ligne[5:].strip()
                if donnees == "[DONE]":
                    break
                try:
                    paquet = json.loads(donnees)
                except ValueError:
                    continue
                if paquet.get("usage"):
                    mesures["usage"] = paquet["usage"]
                choix = paquet.get("choices") or []
                if not choix:
                    continue
                delta = choix[0].get("delta") or {}
                if (delta.get("content") or delta.get("reasoning_content")
                        or delta.get("reasoning")) and t_premier is None:
                    t_premier = time.monotonic()
                pensee = delta.get("reasoning_content") or delta.get("reasoning")
                if pensee:
                    reflexion += 1
                    if args.voir_reflexion:
                        print(pensee, end="", file=sys.stderr, flush=True)
                    elif reflexion % 25 == 1:
                        print(f"\r(le modèle réfléchit… {reflexion} morceaux)", end="",
                              file=sys.stderr, flush=True)
                contenu = delta.get("content")
                if contenu:
                    if t_reponse is None:
                        t_reponse = time.monotonic()
                    if reflexion and not texte:
                        print("\n", file=sys.stderr, flush=True)
                    print(contenu, end="", flush=True)
                    texte.append(contenu)
    except requests.exceptions.ReadTimeout:
        print(f"\n(Le serveur n'a rien envoyé pendant {args.delai} s : abandon. "
              "Essaie -n 3, ou --delai 1200.)", file=sys.stderr)
    except KeyboardInterrupt:
        print("\n(interrompu)", file=sys.stderr)
    print()
    t_fin = time.monotonic()
    mesures.update({
        "lecture": (t_premier or t_fin) - t_envoi,
        "reflexion": ((t_reponse or t_fin) - t_premier) if (t_premier and reflexion) else 0.0,
        "reponse": (t_fin - t_reponse) if t_reponse else 0.0,
        "morceaux_reflexion": reflexion, "morceaux_reponse": len(texte),
    })
    if reflexion and not texte:
        print("(le modèle n'a produit que de la réflexion, sans réponse : augmente "
              "--max-tokens ou désactive le raisonnement du modèle)", file=sys.stderr)
    return "".join(texte)


RE_NUMERO = re.compile(r"^\s*\[(\d+)\]\s*(.*)$")


def lire_traductions(texte, debut, nombre):
    """« [3] Une salle de classe ? » … -> {3: "Une salle de classe ?"}.
    Une ligne sans numéro complète la traduction précédente. Si le modèle
    n'a mis aucun numéro et qu'il n'y avait qu'un document, tout le texte
    lui revient."""
    traductions, courant = {}, None
    for ligne in texte.splitlines():
        m = RE_NUMERO.match(ligne)
        if m and debut <= int(m.group(1)) < debut + nombre:
            courant = int(m.group(1))
            traductions[courant] = m.group(2).strip()
        elif courant is not None and ligne.strip():
            traductions[courant] += " " + ligne.strip()
    if not traductions and nombre == 1 and texte.strip():
        traductions[debut] = texte.strip()
    return traductions


def afficher_timing(t_recherche, t_aides, m, total, aides="aides Apertium"):
    """Bilan des durées, avec les nombres de tokens si le serveur les fournit."""
    u = m.get("usage") or {}
    lignes = [
        f"recherche (BM25 + vecteurs)      {duree(t_recherche)}",
        f"{aides:<33}{duree(t_aides)}",
        f"lecture du contexte par le LLM   {duree(m.get('lecture', 0))}"
        + (f"  ({u['prompt_tokens']} tokens)" if u.get("prompt_tokens") else ""),
    ]
    if m.get("morceaux_reflexion"):
        lignes.append(f"réflexion                        {duree(m['reflexion'])}"
                      f"  ({m['morceaux_reflexion']} morceaux)")
    lignes.append(f"rédaction de la réponse          {duree(m.get('reponse', 0))}"
                  f"  ({m.get('morceaux_reponse', 0)} morceaux)")
    generation = m.get("reflexion", 0) + m.get("reponse", 0)
    if u.get("completion_tokens") and generation > 0:
        lignes.append(f"vitesse de génération            "
                      f"{u['completion_tokens'] / generation:.1f} tokens/s".replace(".", ",", 1)
                      + f"  ({u['completion_tokens']} tokens)")
    lignes.append(f"TOTAL                            {duree(total)}")
    print("\n=== Timing ===", file=sys.stderr)
    for l in lignes:
        print("  " + l, file=sys.stderr)
