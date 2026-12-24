# rag-breton-v2

*[English version](README-en.md)*

> **Version en développement.** La version stable, décrite dans l'article du blog d'Anakeyn, est [Anakeyn/rag-breton](https://github.com/Anakeyn/rag-breton). La V2 remplace LM Studio par llama.cpp, réunit les réglages dans `breton.toml` et utilise par défaut le modèle Qwen3.6-35B-A3B à la place de Gemma 4 (voir « Choix du modèle »).

Rag-breton est un traducteur **breton → français** qui tourne entièrement en local, sans envoyer de texte sur Internet. Il a été testé sur un ordinateur portable de 2017 doté de 32 Go de mémoire.


Pour chaque phrase à traduire, il fonctionne en trois étapes :

1. **[Apertium](https://www.apertium.org)**, un traducteur libre à base de règles, analyse le breton : il ramène chaque mot à son lemme en défaisant les mutations (*vorlu* → *morlu*), donne sa catégorie, son temps et sa personne, puis établit un mot à mot français. Il fournit aussi sa propre traduction, obtenue par ses règles.
2. Avec l'option `--memoire`, le système cherche dans une **mémoire de traduction** (des phrases bretonnes déjà traduites par des humains) celles qui ressemblent le plus à la phrase à traduire : classement BM25 sur les lemmes d'Apertium, puis filtre par l'indice de Jaccard. Au plus deux exemples sont retenus, ainsi qu'une phrase traduite pour chaque mot inconnu d'Apertium. La phrase à traduire elle-même n'est jamais reprise comme exemple.
3. **Qwen3.6-35B-A3B**, un modèle de langue à poids ouverts servi en local par [llama.cpp](https://github.com/ggml-org/llama.cpp) (logiciel libre, licence MIT), reçoit le mot à mot, la traduction d'Apertium et ces exemples, et rédige une phrase en bon français. En mode mixte (le mode par défaut), il voit aussi la phrase bretonne et les exemples en breton ; en mode habituel, il ne voit aucun breton, et les exemples lui sont donnés en mot à mot.

Pour chercher dans le corpus (environ 400 000 phrases bretonnes) ou expliquer un mot, le système fait une **recherche hybride** : par les mots (BM25 sur les lemmes d'Apertium) et par le sens (similarité cosinus entre vecteurs [bge-m3](https://huggingface.co/BAAI/bge-m3)), fusionnées par *Reciprocal Rank Fusion*.

Le fonctionnement est expliqué en détail dans l'article [Traduire le breton en local : Apertium, Gemma 4 et un RAG hybride](https://www.anakeyn.com/2026/11/26/traduire-le-breton-en-local-apertium-gemma-4-et-un-rag-hybride/), sur le blog d'Anakeyn.

## Ce qu'il faut

| Élément | Version testée | Rôle |
|---|---|---|
| Linux (Ubuntu) | 26.04 LTS | |
| Python | 3.14 | |
| Apertium et apertium-br-fr | 3.9.12 et 0.5.1 (paquets Ubuntu) | analyse du breton, mot à mot |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) (`llama-server`), compilé avec Vulkan | | serveur local des modèles |
| Qwen3.6-35B-A3B (UD-IQ4_XS), fichier GGUF | | rédaction en français |
| ou Gemma 4 26B A4B QAT, fichier GGUF | | idem, ancien modèle par défaut |
| bge-m3, fichier GGUF | | recherche par le sens |

## Matériel nécessaire

| Usage | Mémoire vive | Carte graphique |
|---|---|---|
| Traduire (Qwen3.6-35B-A3B) | 32 Go conseillés : le modèle occupe à lui seul environ 18 Go (16 Go pour Gemma 4 26B A4B) | facultative ; avec 4 Go, la partie commune du modèle y tourne et ses experts sur le processeur (option `--cpu-moe`) : avec Gemma, une traduction de deux phrases courtes passait ainsi de 47 s à 8 s |
| Construire l'index (bge-m3) | 8 Go suffisent | facultative, mais beaucoup plus rapide : une carte NVIDIA de 4 Go (GTX 1050 Ti) suffit |

Configuration testée : portable Acer Aspire 7 (2017), Intel Core i5 à 4 cœurs, 32 Go de mémoire, GeForce GTX 1050 Ti 4 Go, Ubuntu 26.04 LTS.

**Mémoire de la carte.** Sur une carte de 4 Go, la partie commune du modèle de chat et bge-m3 (environ 0,4 Go) tiennent ensemble pour traduire et chercher, mais de justesse. Avant de construire l'index, arrêtez le modèle de chat : `python3 demarrer_serveurs.py --arreter --seulement chat`.

**Durée de l'indexation.** bge-m3 calcule environ 36 phrases par seconde sur la carte graphique, contre 3 à 7 sur le processeur. Pour les quelque 400 000 phrases du corpus, il faut donc environ 3 heures sur la carte, et 16 à 37 heures sur le processeur. Sans carte graphique, l'option `--sans-embeddings` construit en quelques minutes un index de recherche par les mots seuls.

**Avec moins de mémoire**, on peut servir un modèle plus petit (`fichier_chat` dans `breton.toml`), au prix de la qualité de traduction. La commande `phrase`, qui traduit un texte, n'a besoin ni de l'index ni de bge-m3.
## Installation

```bash
sudo apt install python3-venv apertium apertium-br-fr
git clone https://github.com/Anakeyn/rag-breton-v2.git
cd rag-breton-v2
python3 -m venv ~/venv-rag-v2
source ~/venv-rag-v2/bin/activate
pip install -r requirements.txt
echo 'set +H' >> ~/.bashrc     # sinon bash interprète les « ! » des phrases bretonnes
```

Vérifications, environnement activé :

```bash
python3 -c "import numpy, requests, sklearn, openpyxl, fastapi"   # ne doit rien afficher
echo 'Demat' | apertium br-fr                                       # doit répondre « Bonjour »
```

### Serveur des modèles : llama.cpp

Les modèles sont servis par `llama-server`, de [llama.cpp](https://github.com/ggml-org/llama.cpp). On le compile avec Vulkan, qui utilise la carte graphique (NVIDIA, AMD ou Intel) avec le pilote habituel, sans CUDA. Comptez une quinzaine de minutes de compilation :

```bash
sudo apt install git cmake build-essential pkg-config libssl-dev libvulkan-dev glslc spirv-headers vulkan-tools
vulkaninfo --summary                 # doit citer la carte graphique
git clone https://github.com/ggml-org/llama.cpp ~/llama.cpp
cd ~/llama.cpp
cmake -B build -DGGML_VULKAN=ON
cmake --build build --config Release -j 4 --target llama-server
~/llama.cpp/build/bin/llama-server --version
```

Il faut ensuite les deux modèles au format GGUF, à télécharger sur [Hugging Face](https://huggingface.co) : le modèle de chat et bge-m3. Pour le modèle de chat, Qwen3.6-35B-A3B en version UD-IQ4_XS (17,7 Go, licence Apache 2.0) :

```bash
wget -c -P ~/modeles https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/resolve/main/Qwen3.6-35B-A3B-UD-IQ4_XS.gguf
```

`wget -c` reprend un téléchargement interrompu : en cas de coupure, relancez la même commande (`hf download` supporte mal les connexions instables). Les versions Q4_K_M (22 Go et plus) laissent trop peu de mémoire avec 32 Go.

Si LM Studio a déjà téléchargé des modèles, ses fichiers conviennent : `find ~/.lmstudio/models -name '*.gguf'` les retrouve. Indiquez leurs chemins dans la section `[llama_cpp]` de `breton.toml` (`fichier_chat`, `fichier_embedding`).

**Gemma 4 26B A4B** (version QAT, `gemma-4-26B-A4B-it-QAT-Q4_0.gguf` de lmstudio-community) reste utilisable : la configuration `breton-gemma.toml` le désigne. Donnez-la aux deux commandes, `demarrer_serveurs.py --config breton-gemma.toml` et `rag_breton.py --config breton-gemma.toml`. C'est le serveur lancé qui fixe le modèle utilisé : les deux configurations partagent le port 8080.

Puis, depuis le dossier du projet :

```bash
python3 demarrer_serveurs.py                     # modèle de chat (port 8080) et bge-m3 (port 8081)
python3 demarrer_serveurs.py --seulement chat    # modèle de chat seul, pour traduire
python3 demarrer_serveurs.py --etat              # lesquels répondent ?
python3 demarrer_serveurs.py --arreter
```

Pour traduire (commande `phrase`), le modèle de chat suffit. Pour chercher (`cherche`), bge-m3 suffit. `demande` utilise les deux. Les messages des serveurs vont dans `journaux/`.

**Un index construit avec LM Studio reste utilisable** si llama-server sert le même fichier bge-m3. Pour le vérifier : `python3 outils/verifier_vecteurs.py`, qui recalcule quelques vecteurs et les compare à ceux de l'index.

## Traduire un texte

La commande `phrase` n'a pas besoin de l'index : on peut l'utiliser dès l'installation.

```bash
python3 rag_breton.py phrase "Ur sal-glas ? Sal-glas ar brezhoneg!"
python3 rag_breton.py phrase "$(cat lecon.txt)" --par-lots 5 --sortie lecon.html lecon.xlsx
```

| Option | Effet |
|---|---|
| `--sans-llm` | analyse Apertium et mot à mot seuls, instantanés, sans traduction |
| `--par-lots N` | traduit N phrases par requête (5 est un bon compromis) |
| `--une-par-une` | une requête par phrase : plus fidèle, mais lent sur un long texte |
| `--sortie fichier.html / .xlsx / .tsv` | fiche de relecture : breton, mot à mot, traduction, points à vérifier, colonne pour les corrections |
| `--memoire` (et `--exemples N`) | donne au modèle des phrases proches déjà traduites par des humains (nécessite l'index) |
| `--toponymes fichier.tsv` | noms de lieux bretons avec leur nom français (voir « Données ») |
| `--commune Douarnenez` | commune dont parle le texte, pour choisir entre des lieux homonymes |
| `--complements`, `--variantes` | autres dictionnaires personnels que ceux du dépôt |
| `--grobol` | traduit avec le petit modèle de Loïc Grobol, sans modèle de chat (voir « Mode m2m100 ») |
| `--avec-grobol` | donne aussi au modèle de chat la traduction de Loïc Grobol : formulation plus proche d'une traduction humaine, un peu plus lent |
| `--serveur <URL>` | autre serveur de chat compatible OpenAI (par défaut celui de `breton.toml`) |

Une fiche HTML déjà faite se convertit en Excel sans relancer la traduction : `python3 rag_breton.py fiche lecon.html lecon.xlsx`.

### Interface web

```bash
python3 interface_web.py      # puis ouvrir http://127.0.0.1:8000
```

ou, pour tout démarrer d'un coup (serveur du modèle de chat, puis interface) : `source demarrerWeb.sh`.

L'interface lance simplement `rag_breton.py phrase` : elle donne les mêmes résultats et utilise les mêmes fichiers. Elle traduit un seul texte à la fois et n'écoute que la machine elle-même.

## Chercher dans le corpus

Ces commandes ont besoin de l'index (voir « Construire l'index »).

```bash
python3 rag_breton.py mot morlu                                 # toutes les phrases avec le lemme, toutes mutations
python3 rag_breton.py cherche "ar vro hag ar mor"               # recherche hybride, sans LLM
python3 rag_breton.py demande "Que disent les phrases sur la marine ?"
python3 rag_breton.py demande "Traduis et commente ces phrases" --cherche "morlu" -n 5
python3 rag_breton.py demande --explique --cherche "morlu" -n 3  # analyse grammaticale mot à mot
```

`--sans-vecteurs`, placé avant ou après la commande, force la recherche par les mots seuls.

## Données

**Aucun corpus n'est inclus dans ce dépôt.** Toutes les sources sont libres, mais volumineuses ; chacun les télécharge à leur source, puis construit son propre index. L'arborescence attendue est :

```
donnees/
├── corpus/          fichiers téléchargés
└── dictionnaires/   ofis_br_fr.tsv, tatoeba_br_fr.tsv, toponymes.tsv
```

| Source | Licence | Téléchargement | Fichier pour l'index |
|---|---|---|---|
| Wikipédia en breton, 100 000 phrases (Leipzig Corpora Collection, 2021) | CC BY | [wortschatz.uni-leipzig.de](https://wortschatz.uni-leipzig.de/en/download/bre), archive `bre_wikipedia_2021_100K` | `bre_wikipedia_2021_100K-sentences.txt`, lu tel quel |
| Wikipédia en breton, 258 229 phrases (gweltou, mars 2024) | jeu de données Apache 2.0, textes CC BY-SA | [huggingface.co/datasets/gweltou/wikipedia-br-20240325](https://huggingface.co/datasets/gweltou/wikipedia-br-20240325) | `data.txt`, renommé `wikipedia_br_2024.txt` |
| Paires breton–français de l'Office public de la langue bretonne | CC BY 4.0 | [github.com/Ofis-publik-ar-brezhoneg/breton-french-corpus](https://github.com/Ofis-publik-ar-brezhoneg/breton-french-corpus) | `ofis_br_fr.tsv` (colonnes à inverser, voir ci-dessous) |
| Tatoeba breton–français, via OPUS | CC BY 2.0 FR | [opus.nlpl.eu](https://opus.nlpl.eu/corpora-search/fr&br), format Moses | `tatoeba_br_fr.tsv` (voir ci-dessous) |
| Corpus aligné et base de toponymie KerOfis de l'Office | ODbL | [fr.brezhoneg.bzh, données libres](https://www.fr.brezhoneg.bzh/212-donnees-libres-de-droits.htm) | `korpus_oplb.tsv` et `toponymes.tsv` (voir ci-dessous) |
| Traductions de Wikipédia faites avec Content Translation (français → breton) | CC BY-SA 4.0 | [Bretagne/cx-corpora-br](https://huggingface.co/datasets/Bretagne/cx-corpora-br) | `hf_cx_corpora_br_fr.tsv`, par `outils/telecharger_hf.py` |
| Paires Wikimedia, via OPUS | CC BY-SA | [Bretagne/wikimedia_br_fr](https://huggingface.co/datasets/Bretagne/wikimedia_br_fr) | `hf_wikimedia_br_fr.tsv`, idem |
| Lexique GATITOS | CC BY 4.0 | [Bretagne/gatitos_br_fr_en](https://huggingface.co/datasets/Bretagne/gatitos_br_fr_en) | `hf_gatitos_br_fr.tsv`, idem |
| Interfaces de GNOME et d'Ubuntu, via OPUS | GPL | [Bretagne/GNOME_br_fr](https://huggingface.co/datasets/Bretagne/GNOME_br_fr), [Bretagne/Ubuntu_br_fr](https://huggingface.co/datasets/Bretagne/Ubuntu_br_fr) | `hf_gnome_br_fr.tsv`, `hf_ubuntu_br_fr.tsv`, idem |

**Mise en forme des paires.** Le programme lit les paires au format `breton<TAB>français`.

```bash
# Office public : le fichier est en français<TAB>breton, on inverse les colonnes
awk -F'\t' 'NF>=2 {print $2"\t"$1}' fr-br-corpus.tsv > donnees/dictionnaires/ofis_br_fr.tsv
# Tatoeba (format Moses : deux fichiers alignés ligne à ligne)
paste Tatoeba.br-fr.br Tatoeba.br-fr.fr > donnees/dictionnaires/tatoeba_br_fr.tsv
# Données libres de l'Office : corpus aligné et KerOfis
python3 -m preparation.donnees_oplb corpus Korpus-frazennou-brezhonek.csv Korpus-frazennou-gallek.csv korpus_oplb.tsv
python3 -m preparation.donnees_oplb kerofis toponymie_lechanvadurezh_AAAAMMJJ.csv donnees/dictionnaires/toponymes.tsv
```

**Paires de Hugging Face.** Les cinq dernières sources de la table viennent de la collection « BR - Traduction (propre) » de l'organisation [Bretagne](https://huggingface.co/Bretagne). Un script les télécharge, les nettoie et les écrit dans `donnees/dictionnaires/` (il faut `pyarrow`, dans `requirements.txt`) :

```bash
python3 outils/telecharger_hf.py            # toutes ; --liste pour les voir
```

D'autres jeux de cette collection sont écartés exprès : `Kontan_kaoz` et ARBRES/Autogramm servent à l'évaluation (et ARBRES est sous licence non commerciale) ; la Bible est sous droits ; OpenSubtitles n'a pas de licence connue ; dans `cronfa-cy-br-fr`, le français est une traduction automatique.

Vérifiez la première ligne de `ofis_br_fr.tsv` : si le fichier de l'Office commence par une ligne d'en-têtes, supprimez-la. Les noms des fichiers Tatoeba dépendent de la version téléchargée sur OPUS.

`toponymes.tsv` est lu par défaut dans `donnees/dictionnaires/`. S'il manque, les noms de lieux sont seulement devinés d'après leur majuscule.

## Construire l'index

L'index (`index_breton/`) contient les phrases, leurs lemmes Apertium et un vecteur bge-m3 par phrase. On le construit une fois, en donnant tous les fichiers du corpus, toujours dans le même ordre :

```bash
systemd-inhibit --what=sleep:idle python3 rag_breton_preparation.py \
  bre_wikipedia_2021_100K/bre_wikipedia_2021_100K-sentences.txt \
  wikipedia_br_2024.txt ofis_br_fr.tsv tatoeba_br_fr.tsv korpus_oplb.tsv \
  hf_cx_corpora_br_fr.tsv hf_wikimedia_br_fr.tsv hf_gatitos_br_fr.tsv \
  hf_gnome_br_fr.tsv hf_ubuntu_br_fr.tsv
```

- Les doublons entre sources sont écartés.
- Pour ajouter un corpus, on le met **à la fin** de la liste. Seuls les vecteurs des nouvelles phrases sont calculés.
- Si le calcul est interrompu, il suffit de relancer la même commande : il reprend où il s'était arrêté.
- `--sans-embeddings` construit seulement l'index par les mots, en quelques minutes, sans bge-m3.
- `--max 200 --index essai` construit un petit index d'essai dans un autre dossier.

**Durée.** Calculer les vecteurs de 400 000 phrases prend du temps : sur le processeur, bge-m3 traite 3 à 7 phrases par seconde. Sur une carte graphique, même modeste (GTX 1050 Ti, 4 Go), il en traite environ 36. Ces vitesses ont été mesurées avec LM Studio ; avec llama-server, bge-m3 tourne sur la carte grâce à l'option `-ngl 99` de `breton.toml`. L'index complet occupe environ 1,6 Go.

## Dictionnaires personnels

- **`complements.tsv`** contient des sens et des expressions absents d'Apertium ou mal traduits par lui (`breton<TAB>français`). Ses entrées ont priorité sur Apertium.
- **`variantes.tsv`** ramène des graphies dialectales ou anciennes au breton unifié (*peurunvan*) avant l'analyse.

Les deux fichiers du dépôt ont été établis à partir des textes de mise au point du projet. Vous pouvez les compléter, ou en donner d'autres avec `--complements` et `--variantes`.

Les scripts de `outils/complements/` aident à les enrichir. `generer_a_valider.py` liste les mots qu'Apertium ne connaît pas dans un texte, et `integrer_validations.py` ajoute les propositions validées par un relecteur.

## Configuration

Tout ce qui est propre au breton et à l'installation est réuni dans **`breton.toml`** : langues, paire Apertium et dossiers où la chercher, adresses des serveurs, fichiers des modèles et options de llama-server, chemins de l'index et des dictionnaires, abréviations à développer, et les consignes (*prompts*) données au modèle. On peut donc modifier une consigne ou un chemin sans toucher au code.

Une option de la ligne de commande l'emporte toujours sur le fichier. Les chemins relatifs du fichier sont comptés à partir de son propre dossier.

Pour utiliser une autre configuration, on copie `breton.toml`, on l'adapte, puis on la désigne :

```bash
python3 rag_breton.py --config ma_config.toml phrase "Demat"
python3 interface_web.py --config ma_config.toml
export RAG_CONFIG=ma_config.toml      # ou pour toute la session
```

## Moteur et module de paire

Le moteur (recherche, dialogue avec le modèle, fiches) ne sait rien du breton. Ce qui est propre à une langue se trouve à deux endroits :

- **les réglages et les consignes**, dans le fichier de configuration (`breton.toml`) : paire Apertium, modèles, chemins, abréviations, consignes données au modèle, forme d'un mot ;
- **les règles de grammaire**, dans un module de paire, `paires/br_fr/` : analyse et mot à mot (`grammaire.py`), mutations, formes de *kaout* et dérivés (`morphologie.py`). Ce sont des programmes, pas des réglages.

Le module est choisi dans la configuration :

```toml
[langues]
module = "paires.br_fr"
```

Le module `paires.aucune` ne contient aucune règle : le modèle travaille alors avec la recherche hybride et, s'il y en a une, la paire Apertium. C'est le point de départ d'une autre langue ou d'un RAG sectoriel. Les fonctions qu'un module de paire peut fournir sont décrites dans `paires/__init__.py` ; celles qui manquent sont remplacées par celles du module vide.

## Choix du modèle

Qwen3.6-35B-A3B a remplacé Gemma 4 26B A4B comme modèle par défaut après une comparaison sur deux jeux de test, avec les mêmes aides (Apertium, mémoire, règles) :

| Jeu de test | Mesure | Gemma 4 26B A4B | Qwen3.6-35B-A3B |
|---|---|---|---|
| ARBRES-Kenstur, 200 phrases isolées de plusieurs dialectes (`--une-par-une`) | chrF | 41,5 | **46,9** |
| | BLEU | 15,6 | **22,2** |
| | COMET | 52,9 | **61,5** |
| *Kontañ kaoz*, extraits 6 et 7, 98 phrases de texte suivi (`--par-lots 5 --memoire`) | chrF | 62,5 | **66,5** |
| | BLEU | 35,0 | **41,6** |
| | durée | 25 min 46 s | **18 min 06 s** |

Qwen devine mieux les mots qu'Apertium ne connaît pas, en particulier les formes dialectales. Il génère un peu plus lentement que Gemma, mais lit plus vite le contexte en lots : sur un texte suivi, il termine plus tôt. Mesures faites sur la configuration testée (portable de 2017, carte de 4 Go). Toutes les mesures sont dans [evaluation/resultats.md](evaluation/resultats.md).

Voici tous les modèles essayés sur les extraits 8 à 14 de *Kontañ kaoz* (336 lignes jamais utilisées pour les réglages), avec les traducteurs voisins. Les lignes « rag-breton » sont en mode mixte, avec `--par-lots 5 --memoire` :

| Outil | chrF | Intervalle à 95 % | BLEU | COMET |
|---|---|---|---|---|
| Office public (en ligne) | 66,7 | 65,2 – 68,3 | 44,0 | 81,8 |
| rag-breton, Qwen3.6-35B-A3B | 63,5 | 62,0 – 65,0 | 37,7 | 81,9 |
| rag-breton, Gemma 4 26B A4B | 60,0 | 58,5 – 61,5 | 33,5 | 77,0 |
| rag-breton, Qwen3.5-9B | 59,7 | 58,1 – 61,2 | 32,9 | 78,1 |
| rag-breton, Qwen3.5-4B | 56,4 | 54,8 – 57,9 | 29,4 | 75,7 |
| Loïc Grobol, `--grobol` | 55,7 | 53,9 – 57,3 | 31,1 | 73,1 |
| Kellag | 52,9 | 51,4 – 54,5 | 28,5 | 72,8 |
| Apertium seul | 49,4 | 48,1 – 50,7 | 18,8 | 59,2 |

chrF et BLEU mesurent la ressemblance avec la traduction humaine, COMET plutôt le sens. Qwen3.6-35B-A3B est le meilleur choix local : il est au niveau de l'Office public pour le sens, et un peu derrière pour la formulation. Qwen3.5-9B fait à peu près jeu égal avec Gemma 4. Qwen3.5-4B et le modèle de Loïc Grobol sont trop proches pour être départagés en chrF.

## Mode direct, sans Apertium

La commande `phrase` a deux modes :

- **mode habituel** : Apertium analyse la phrase, le script en tire un mot à mot français et des notes de grammaire, et le modèle ne voit que ce français ;
- **mode direct** (`--direct`) : le modèle voit la phrase source elle-même, suivie d'exemples traduits par un humain, tirés de l'index par la recherche hybride (4 par phrase, `--exemples N` pour changer). C'est le RAG de traduction classique.

Un troisième mode, **mixte**, garde le mot à mot et les notes et y ajoute la phrase source ; la consigne (`legende_mixte`) dit que le mot à mot et les notes l'emportent en cas de désaccord. **C'est le mode par défaut** (`[traduction] mode` dans `breton.toml`, `--mode` pour en changer) : sur les extraits 8 à 14 de *Kontañ kaoz* (336 lignes jamais utilisées pour les réglages), il obtient un chrF de 59,0, contre 55,7 pour le mode habituel et 47,2 pour le mode direct (mesures faites avec Gemma 4).

Le mode direct est obligé quand la configuration n'a pas de section `[apertium]` : c'est ce qui permet d'utiliser le système pour une paire de langues sans Apertium, à condition d'avoir un corpus de phrases alignées. Ses consignes sont dans `breton.toml` (`systeme_direct`, `legende_direct`, `traduire_*_direct`).

```bash
python3 rag_breton.py phrase "$(cat texte.txt)" --par-lots 5 --direct
```

## Mode m2m100 : le modèle de Loïc Grobol, pour les petites machines

Avec `--grobol` (ou `--mode m2m100`), la traduction est faite par [m2m100_418M_br_fr](https://huggingface.co/lgrobol/m2m100_418M_br_fr), un petit modèle de traduction de Loïc Grobol, sous licence MIT. Il n'a besoin ni de llama-server, ni de l'index, ni de bge-m3. Apertium donne toujours l'analyse et le mot à mot, dans l'affichage et dans la fiche de relecture, mais le modèle ne les voit pas : il ne reçoit que la phrase bretonne. Les règles de grammaire et `complements.tsv` n'améliorent donc pas sa traduction.

Ce modèle demande PyTorch, à installer dans un environnement séparé :

```bash
python3 -m venv ~/venv-grobol
~/venv-grobol/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
~/venv-grobol/bin/pip install transformers sentencepiece
```

Puis, depuis l'environnement habituel (`venv-rag-v2`) :

```bash
python3 rag_breton.py phrase "$(cat texte.txt)" --grobol --sortie fiche.html
```

Le premier lancement télécharge le modèle (environ 2 Go) ; ensuite, tout se fait hors ligne. Les réglages sont dans la section `[m2m100]` de `breton.toml` : modèle, environnement Python, nombre de phrases traduites ensemble. Pour en faire le mode par défaut, écrivez `mode = "m2m100"` dans la section `[traduction]`. Dans l'interface web, choisissez « Grobol » dans la liste des modes ; lancez alors `python3 interface_web.py` directement, car `demarrerWeb.sh` démarre aussi le modèle de chat.

**Quand l'utiliser ?** Sur un Lenovo G700 (Celeron 1000M à 2 cœurs, sans AVX2, 8 Go de mémoire), nous avons mesuré, pour deux phrases courtes :

| | Temps par phrase |
|---|---|
| rag-breton avec Qwen3.5-4B | 321 s |
| Grobol | 7,5 s |

Deux phrases ne donnent qu'un ordre de grandeur. Sur la configuration testée (Acer Aspire 7, calcul sur le processeur), les 336 lignes des extraits 8 à 14 ont demandé 10 min 45 s, soit 1,9 s par ligne, analyse d'Apertium comprise.

Sur une petite machine, c'est donc le mode conseillé pour simplement traduire : sa qualité est proche de celle de Qwen3.5-4B (voir « Choix du modèle »). Un modèle de chat reste nécessaire pour tenir compte de vos dictionnaires personnels et des exemples de la mémoire de traduction. Quand la machine le permet, le mode mixte avec Qwen3.6-35B-A3B reste préférable. Le modèle de Loïc Grobol a été entraîné entre autres sur les phrases d'ARBRES : ne l'évaluez pas sur ce corpus.

### Qwen avec l'aide de Grobol

Avec `--avec-grobol`, le modèle de Loïc Grobol traduit d'abord le texte, puis Qwen reçoit sa traduction parmi les autres aides. La consigne (`legende_grobol`) lui dit de s'en servir pour la tournure et les mots inconnus, mais de suivre le mot à mot et les notes en cas de désaccord.

```bash
python3 rag_breton.py phrase "$(cat texte.txt)" --par-lots 5 --memoire --avec-grobol
```

Résultats avec Qwen3.6-35B-A3B, `--par-lots 5 --memoire`, sur les extraits 8 à 14 de *Kontañ kaoz* (336 lignes jamais utilisées pour les réglages) :

| | chrF | BLEU | COMET | Cosinus bge-m3 |
|---|---|---|---|---|
| Qwen sans Grobol | 63,3 | 37,6 | 82,0 | 91,7 |
| **Qwen avec Grobol** | **64,9** | **40,2** | 82,2 | 91,8 |
| Office public (en ligne) | 66,7 | 44,0 | 81,8 | 91,6 |

L'aide de Grobol améliore la formulation : le gain est significatif en chrF et en BLEU (test apparié de sacrebleu, p = 0,001). Elle ne change pas le sens de façon mesurable : en COMET et en cosinus, les trois lignes sont à égalité, avec des intervalles qui se recouvrent presque entièrement. Il reste 1,8 point de chrF d'écart avec l'Office public. Les passages sans et avec Grobol ont été faits à la suite, avec le même code ; c'est pourquoi le score sans Grobol diffère un peu de celui de la section « Choix du modèle » (63,5).

Cette aide demande l'environnement `~/venv-grobol` décrit plus haut, et ajoute environ 2 secondes par phrase sur la configuration testée, sans compter un contexte un peu plus long pour Qwen. Elle est donc désactivée par défaut. Pour l'activer partout, y compris dans l'interface web, écrivez `avec_grobol = true` dans la section `[traduction]` de `breton.toml` ; `--sans-grobol` la désactive pour une commande.

## Organisation du code

```
rag_breton_preparation.py   construire ou compléter l'index
rag_breton.py               traduire et chercher : mot, cherche, demande, phrase, fiche
interface_web.py            interface web locale (FastAPI) pour la commande phrase
demarrer_serveurs.py        démarre, vérifie ou arrête les serveurs llama-server
demarrerWeb.sh              démarre le serveur du modèle de chat et l'interface
breton.toml                 configuration : langues, Apertium, modèles, chemins, consignes (Qwen)
breton-gemma.toml           la même, avec Gemma 4 comme modèle de chat
complements.tsv             dictionnaire personnel : sens et expressions
variantes.tsv               graphies dialectales → breton unifié
commun/                     configuration, appels à Apertium, vecteurs bge-m3, textes, choix du module de paire
paires/br_fr/               règles du breton vers le français : grammaire, mutations, dérivés
paires/aucune/              module de paire vide (aucune règle)
preparation/                lecture des corpus, écriture de l'index, données de l'Office
traduction/                 recherche, mémoire, dialogue avec le modèle, fiches
outils/complements/         enrichir complements.tsv et variantes.tsv
evaluation/                 scripts de comparaison des traducteurs
```

Les règles de grammaire sont dans `paires/br_fr/grammaire.py` ; les consignes du modèle et les réglages (serveurs, modèles, chemins) dans `breton.toml`.

## Autres traducteurs breton → français en local

D'autres projets ont fait un autre choix : réentraîner un petit modèle de traduction sur des paires de phrases breton–français. Ces modèles comptent 418 millions de paramètres (contre 35 milliards pour Qwen3.6-35B-A3B, dont environ 3 milliards actifs pour chaque mot) et occupent environ 2 Go de mémoire. Ils tournent sur un portable courant, sans carte graphique.

N'hésitez pas à faire vos propres comparaisons :

- **Kellag** (breton → français), du projet [GweLLM](https://github.com/blackccpie/GweLLM) d'Albert Murienne : [amurienne/kellag-m2m100](https://huggingface.co/amurienne/kellag-m2m100). Le même projet propose aussi **Gallek**, pour l'autre sens (français → breton) ;
- **m2m100_418M_br_fr** de Loïc Grobol (breton → français) : [lgrobol/m2m100_418M_br_fr](https://huggingface.co/lgrobol/m2m100_418M_br_fr).

Il existe aussi des traducteurs en ligne, comme celui de l'[Office public de la langue bretonne](https://niverel.brezhoneg.bzh/fr/troer/) ou celui d'[Apertium](https://www.apertium.org/index.fra.html#?dir=bre-fra) (breton → français seulement, le même moteur que celui utilisé ici pour l'analyse), mais le texte à traduire est alors envoyé sur leurs serveurs.

Nous avons comparé plusieurs de ces outils : les scripts et les résultats sont dans [evaluation/](evaluation/).

## Projet lié

[Apertium2iramuteq-breton](https://github.com/Anakeyn/Apertium2iramuteq-breton) : un dictionnaire breton pour le logiciel d'analyse de textes IRaMuTeQ, tiré lui aussi d'Apertium.

## Licence

Code et dictionnaires personnels : **GPL-3.0-or-later**, © 2026 Anakeyn – Pierre Rouarch. Voir [LICENSE](LICENSE).

Apertium et apertium-br-fr (GPL 2), llama.cpp (MIT), Qwen3.6 et Gemma 4 (Apache 2.0), bge-m3 (MIT) et m2m100_418M_br_fr de Loïc Grobol (MIT) sont des dépendances installées à part, sous leurs propres licences. Les fichiers tirés des données de l'Office (`korpus_oplb.tsv`, `toponymes.tsv`) restent sous licence ODbL.

## Sources et citations

- Leipzig Corpora Collection (2021) : *Breton Wikipedia corpus based on material from 2021*. D. Goldhahn, T. Eckart et U. Quasthoff (2012), *Building Large Monolingual Dictionaries at the Leipzig Corpora Collection: From 100 to 200 Languages*, LREC'12.
- gweltou (Gweltaz DG), [wikipedia-br-20240325](https://huggingface.co/datasets/gweltou/wikipedia-br-20240325), Hugging Face.
- Office public de la langue bretonne : [breton-french-corpus](https://github.com/Ofis-publik-ar-brezhoneg/breton-french-corpus) (CC BY 4.0), [données libres](https://www.fr.brezhoneg.bzh/212-donnees-libres-de-droits.htm) (ODbL).
- Tatoeba, via OPUS : J. Tiedemann (2012), *Parallel Data, Tools and Interfaces in OPUS*, LREC'12.
- Organisation [Bretagne](https://huggingface.co/Bretagne) sur Hugging Face, collection « BR - Traduction (propre) » ; Wikimedia [Content Translation](https://www.mediawiki.org/wiki/Content_translation) ; GATITOS : A. Jones et al. (2023), *Bilex Rx: Lexical Data Augmentation for Massively Multilingual Machine Translation*, arXiv:2303.15265.
- [Apertium](https://www.apertium.org) et [apertium-br-fr](https://github.com/apertium/apertium-br-fr).
- Yann-Bêr Rivalin et Mélanie Jouitteau (2026), *Kontan-kaoz* [jeu de données], Zenodo. [doi.org/10.5281/zenodo.18220727](https://doi.org/10.5281/zenodo.18220727)

### Données issues du Wiktionnaire

Une partie de `variantes.tsv` et de `complements.tsv` provient du Wiktionnaire
en français (extraction Wiktextract, kaikki.org), sous licence CC BY-SA 4.0.
Ces lignes portent la mention « Wiktionnaire (CC BY-SA) » dans leur dernière colonne.
L'outil `outils/wiktionnaire_variantes.py` permet de refaire l'extraction ;
le fichier JSONL source (`donnees/wiktionnaire/`) n'est pas versionné.
