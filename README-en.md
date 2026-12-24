# rag-breton-v2

*[Version française](README.md)*

> **Development version.** The stable version, described in the article on the Anakeyn blog, is [Anakeyn/rag-breton](https://github.com/Anakeyn/rag-breton). V2 replaces LM Studio with llama.cpp, gathers the settings in `breton.toml` and uses the Qwen3.6-35B-A3B model by default instead of Gemma 4 (see "Choice of model").

Rag-breton is a **Breton → French** translator that runs entirely on your own computer, without sending any text over the Internet. It has been tested on a 2017 laptop with 32 GB of memory.

Breton is a Celtic language spoken in Brittany (France). Like many minoritised languages, it is poorly served by large language models, which have seen very little Breton text. Rag-breton therefore does not rely on a language model to read Breton on its own: a rule-based analyser does the analysis, and the language model mainly writes French.

For each sentence to translate, it works in three steps:

1. **[Apertium](https://www.apertium.org)**, a free rule-based translator, analyses the Breton sentence: it reduces each word to its lemma, undoing the initial consonant mutations typical of Breton (*vorlu* → *morlu*), gives its part of speech, tense and person, and builds a word-by-word French gloss. It also provides its own rule-based translation.
2. With the `--memoire` option, the system searches a **translation memory** (Breton sentences already translated by humans) for those most similar to the sentence: BM25 ranking on Apertium lemmas, then a Jaccard index filter. At most two examples are kept, plus one translated sentence for each word unknown to Apertium. The sentence to translate is never used as an example.
3. **Qwen3.6-35B-A3B**, an open-weight language model served locally by [llama.cpp](https://github.com/ggml-org/llama.cpp) (free software, MIT licence), receives the word-by-word gloss, Apertium's translation and these examples, and writes a sentence in good French. In mixed mode (the default), it also sees the Breton sentence and the examples in Breton; in usual mode, it sees no Breton at all, and the examples are given to it as word-by-word glosses.

To search the corpus (about 400,000 Breton sentences) or explain a word, the system runs a **hybrid search**: by words (BM25 on Apertium lemmas) and by meaning (cosine similarity between [bge-m3](https://huggingface.co/BAAI/bge-m3) vectors), merged by *Reciprocal Rank Fusion*.

How it works is explained in detail (in French) in the article [Traduire le breton en local : Apertium, Gemma 4 et un RAG hybride](https://www.anakeyn.com/2026/11/26/traduire-le-breton-en-local-apertium-gemma-4-et-un-rag-hybride/), on the Anakeyn blog.

**Note:** the commands, options and messages of the program are in French (for example `phrase` = sentence, `cherche` = search, `demande` = ask, `--memoire` = memory). They are explained below.

## Requirements

| Component | Tested version | Role |
|---|---|---|
| Linux (Ubuntu) | 26.04 LTS | |
| Python | 3.14 | |
| Apertium and apertium-br-fr | 3.9.12 and 0.5.1 (Ubuntu packages) | Breton analysis, word-by-word gloss |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) (`llama-server`), built with Vulkan | | local model server |
| Qwen3.6-35B-A3B (UD-IQ4_XS), GGUF file | | writing in French |
| or Gemma 4 26B A4B QAT, GGUF file | | same, former default model |
| bge-m3, GGUF file | | search by meaning |

## Hardware

| Use | Memory | Graphics card |
|---|---|---|
| Translating (Qwen3.6-35B-A3B) | 32 GB recommended: the model alone takes about 18 GB (16 GB for Gemma 4 26B A4B) | optional; with 4 GB, the model's shared part runs on it and its experts on the CPU (`--cpu-moe` option): with Gemma, translating two short sentences dropped from 47 s to 8 s |
| Building the index (bge-m3) | 8 GB is enough | optional, but much faster: a 4 GB NVIDIA card (GTX 1050 Ti) is enough |

Tested configuration: Acer Aspire 7 laptop (2017), 4-core Intel Core i5, 32 GB of memory, GeForce GTX 1050 Ti 4 GB, Ubuntu 26.04 LTS.

**Graphics memory.** On a 4 GB card, the chat model's shared part and bge-m3 (about 0.4 GB) fit together for translating and searching, but only just. Before building the index, stop the chat model: `python3 demarrer_serveurs.py --arreter --seulement chat`.

**Indexing time.** bge-m3 encodes about 36 sentences per second on the graphics card, against 3 to 7 on the CPU. For the roughly 400,000 sentences of the corpus, this takes about 3 hours on the card, and 16 to 37 hours on the CPU. Without a graphics card, the `--sans-embeddings` option builds a word-only search index in a few minutes.

**With less memory**, you can serve a smaller model (`fichier_chat` in `breton.toml`), at the cost of translation quality. The `phrase` command, which translates a text, needs neither the index nor bge-m3.

## Installation

```bash
sudo apt install python3-venv apertium apertium-br-fr
git clone https://github.com/Anakeyn/rag-breton-v2.git
cd rag-breton-v2
python3 -m venv ~/venv-rag-v2
source ~/venv-rag-v2/bin/activate
pip install -r requirements.txt
echo 'set +H' >> ~/.bashrc     # otherwise bash interprets the "!" in Breton sentences
```

Checks, with the environment activated:

```bash
python3 -c "import numpy, requests, sklearn, openpyxl, fastapi"   # should print nothing
echo 'Demat' | apertium br-fr                                       # should answer "Bonjour"
```

### Model server: llama.cpp

The models are served by `llama-server`, from [llama.cpp](https://github.com/ggml-org/llama.cpp). Build it with Vulkan, which uses the graphics card (NVIDIA, AMD or Intel) with the usual driver, without CUDA. The build takes about fifteen minutes:

```bash
sudo apt install git cmake build-essential pkg-config libssl-dev libvulkan-dev glslc spirv-headers vulkan-tools
vulkaninfo --summary                 # should list the graphics card
git clone https://github.com/ggml-org/llama.cpp ~/llama.cpp
cd ~/llama.cpp
cmake -B build -DGGML_VULKAN=ON
cmake --build build --config Release -j 4 --target llama-server
~/llama.cpp/build/bin/llama-server --version
```

You then need both models in GGUF format, from [Hugging Face](https://huggingface.co): the chat model and bge-m3. For the chat model, Qwen3.6-35B-A3B in its UD-IQ4_XS version (17.7 GB, Apache 2.0 licence):

```bash
wget -c -P ~/modeles https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/resolve/main/Qwen3.6-35B-A3B-UD-IQ4_XS.gguf
```

`wget -c` resumes an interrupted download: if it stops, run the same command again (`hf download` copes badly with unstable connections). The Q4_K_M versions (22 GB and more) leave too little memory with 32 GB.

If LM Studio has already downloaded models, its files will do: `find ~/.lmstudio/models -name '*.gguf'` lists them. Put their paths in the `[llama_cpp]` section of `breton.toml` (`fichier_chat`, `fichier_embedding`).

**Gemma 4 26B A4B** (QAT version, `gemma-4-26B-A4B-it-QAT-Q4_0.gguf` from lmstudio-community) can still be used: the `breton-gemma.toml` configuration points to it. Give it to both commands, `demarrer_serveurs.py --config breton-gemma.toml` and `rag_breton.py --config breton-gemma.toml`. The running server decides which model is used: both configurations share port 8080.

Then, from the project folder:

```bash
python3 demarrer_serveurs.py                     # chat model (port 8080) and bge-m3 (port 8081)
python3 demarrer_serveurs.py --seulement chat    # chat model only, to translate
python3 demarrer_serveurs.py --etat              # which ones answer?
python3 demarrer_serveurs.py --arreter
```

Server messages go to `journaux/`.

**An index built with LM Studio remains usable** if llama-server serves the same bge-m3 file. To check: `python3 outils/verifier_vecteurs.py`, which recomputes a few vectors and compares them with those in the index.

To translate (`phrase` command), the chat model is enough. To search (`cherche`), bge-m3 is enough. `demande` uses both.

## Translating a text

The `phrase` command does not need the index: you can use it right after installation.

```bash
python3 rag_breton.py phrase "Ur sal-glas ? Sal-glas ar brezhoneg!"
python3 rag_breton.py phrase "$(cat lesson.txt)" --par-lots 5 --sortie lesson.html lesson.xlsx
```

| Option | Effect |
|---|---|
| `--sans-llm` | Apertium analysis and word-by-word gloss only, instant, no translation |
| `--par-lots N` | translates N sentences per request (5 is a good compromise) |
| `--une-par-une` | one request per sentence: more faithful, but slow on a long text |
| `--sortie file.html / .xlsx / .tsv` | review sheet: Breton, word-by-word gloss, translation, points to check, a column for corrections |
| `--memoire` (and `--exemples N`) | gives the model similar sentences already translated by humans (requires the index) |
| `--toponymes file.tsv` | Breton place names with their French names (see "Data") |
| `--commune Douarnenez` | the town the text is about, to choose between places with the same name |
| `--complements`, `--variantes` | other personal dictionaries than those of the repository |
| `--grobol` | translates with Loïc Grobol's small model, without a chat model (see "m2m100 mode") |
| `--avec-grobol` | also gives the chat model Loïc Grobol's translation: wording closer to a human translation, slightly slower |
| `--serveur <URL>` | another OpenAI-compatible chat server (default: the one in `breton.toml`) |

An existing HTML review sheet can be converted to Excel without translating again: `python3 rag_breton.py fiche lesson.html lesson.xlsx`.

### Web interface

```bash
python3 interface_web.py      # then open http://127.0.0.1:8000
```

or, to start everything at once (chat model server, then interface): `source demarrerWeb.sh`.

The interface simply runs `rag_breton.py phrase`: it gives the same results and uses the same files. It translates one text at a time and only listens to the local machine.

## Searching the corpus

These commands need the index (see "Building the index").

```bash
python3 rag_breton.py mot morlu                                 # all sentences with this lemma, all mutations
python3 rag_breton.py cherche "ar vro hag ar mor"               # hybrid search, no LLM
python3 rag_breton.py demande "Que disent les phrases sur la marine ?"
python3 rag_breton.py demande "Traduis et commente ces phrases" --cherche "morlu" -n 5
python3 rag_breton.py demande --explique --cherche "morlu" -n 3  # word-by-word grammatical analysis
```

`--sans-vecteurs`, placed before or after the command, forces a word-only search.

## Data

**No corpus is included in this repository.** All sources are free, but large; everyone downloads them from their source and builds their own index. The expected folder structure is:

```
donnees/
├── corpus/          downloaded files
└── dictionnaires/   ofis_br_fr.tsv, tatoeba_br_fr.tsv, toponymes.tsv
```

| Source | Licence | Download | File for the index |
|---|---|---|---|
| Breton Wikipedia, 100,000 sentences (Leipzig Corpora Collection, 2021) | CC BY | [wortschatz.uni-leipzig.de](https://wortschatz.uni-leipzig.de/en/download/bre), archive `bre_wikipedia_2021_100K` | `bre_wikipedia_2021_100K-sentences.txt`, read as is |
| Breton Wikipedia, 258,229 sentences (gweltou, March 2024) | Apache 2.0 dataset, CC BY-SA texts | [huggingface.co/datasets/gweltou/wikipedia-br-20240325](https://huggingface.co/datasets/gweltou/wikipedia-br-20240325) | `data.txt`, renamed `wikipedia_br_2024.txt` |
| Breton–French pairs from the Office public de la langue bretonne (Public Office for the Breton Language) | CC BY 4.0 | [github.com/Ofis-publik-ar-brezhoneg/breton-french-corpus](https://github.com/Ofis-publik-ar-brezhoneg/breton-french-corpus) | `ofis_br_fr.tsv` (columns to swap, see below) |
| Tatoeba Breton–French, via OPUS | CC BY 2.0 FR | [opus.nlpl.eu](https://opus.nlpl.eu/corpora-search/fr&br), Moses format | `tatoeba_br_fr.tsv` (see below) |
| Aligned corpus and KerOfis place-name database of the Office | ODbL | [fr.brezhoneg.bzh, open data](https://www.fr.brezhoneg.bzh/212-donnees-libres-de-droits.htm) | `korpus_oplb.tsv` and `toponymes.tsv` (see below) |
| Wikipedia translations made with Content Translation (French → Breton) | CC BY-SA 4.0 | [Bretagne/cx-corpora-br](https://huggingface.co/datasets/Bretagne/cx-corpora-br) | `hf_cx_corpora_br_fr.tsv`, by `outils/telecharger_hf.py` |
| Wikimedia pairs, via OPUS | CC BY-SA | [Bretagne/wikimedia_br_fr](https://huggingface.co/datasets/Bretagne/wikimedia_br_fr) | `hf_wikimedia_br_fr.tsv`, same |
| GATITOS lexicon | CC BY 4.0 | [Bretagne/gatitos_br_fr_en](https://huggingface.co/datasets/Bretagne/gatitos_br_fr_en) | `hf_gatitos_br_fr.tsv`, same |
| GNOME and Ubuntu interfaces, via OPUS | GPL | [Bretagne/GNOME_br_fr](https://huggingface.co/datasets/Bretagne/GNOME_br_fr), [Bretagne/Ubuntu_br_fr](https://huggingface.co/datasets/Bretagne/Ubuntu_br_fr) | `hf_gnome_br_fr.tsv`, `hf_ubuntu_br_fr.tsv`, same |

**Formatting the pairs.** The program reads pairs in the `breton<TAB>french` format.

```bash
# Office public: the file is french<TAB>breton, swap the columns
awk -F'\t' 'NF>=2 {print $2"\t"$1}' fr-br-corpus.tsv > donnees/dictionnaires/ofis_br_fr.tsv
# Tatoeba (Moses format: two files aligned line by line)
paste Tatoeba.br-fr.br Tatoeba.br-fr.fr > donnees/dictionnaires/tatoeba_br_fr.tsv
# Open data of the Office: aligned corpus and KerOfis
python3 -m preparation.donnees_oplb corpus Korpus-frazennou-brezhonek.csv Korpus-frazennou-gallek.csv korpus_oplb.tsv
python3 -m preparation.donnees_oplb kerofis toponymie_lechanvadurezh_YYYYMMDD.csv donnees/dictionnaires/toponymes.tsv
```

**Hugging Face pairs.** The last five sources in the table come from the "BR - Traduction (propre)" collection of the [Bretagne](https://huggingface.co/Bretagne) organisation. A script downloads them, cleans them and writes them to `donnees/dictionnaires/` (it needs `pyarrow`, listed in `requirements.txt`):

```bash
python3 outils/telecharger_hf.py            # all of them; --liste to list them
```

Other datasets of this collection are left out on purpose: `Kontan_kaoz` and ARBRES/Autogramm are used for evaluation (and ARBRES is under a non-commercial licence); the Bible is under copyright; OpenSubtitles has no known licence; in `cronfa-cy-br-fr`, the French is a machine translation.

Check the first line of `ofis_br_fr.tsv`: if the Office's file starts with a header line, delete it. The names of the Tatoeba files depend on the version downloaded from OPUS.

`toponymes.tsv` is read by default from `donnees/dictionnaires/`. If it is missing, place names are only guessed from their capital letter.

## Building the index

The index (`index_breton/`) holds the sentences, their Apertium lemmas and one bge-m3 vector per sentence. It is built once, giving all the corpus files, always in the same order:

```bash
systemd-inhibit --what=sleep:idle python3 rag_breton_preparation.py \
  bre_wikipedia_2021_100K/bre_wikipedia_2021_100K-sentences.txt \
  wikipedia_br_2024.txt ofis_br_fr.tsv tatoeba_br_fr.tsv korpus_oplb.tsv \
  hf_cx_corpora_br_fr.tsv hf_wikimedia_br_fr.tsv hf_gatitos_br_fr.tsv \
  hf_gnome_br_fr.tsv hf_ubuntu_br_fr.tsv
```

- Duplicates between sources are removed.
- To add a corpus, put it **at the end** of the list. Only the vectors of the new sentences are computed.
- If the computation is interrupted, just run the same command again: it resumes where it stopped.
- `--sans-embeddings` builds only the word index, in a few minutes, without bge-m3.
- `--max 200 --index essai` builds a small test index in another folder.

**Time.** Computing the vectors of 400,000 sentences takes a while: on the CPU, bge-m3 processes 3 to 7 sentences per second. On a graphics card, even a modest one (GTX 1050 Ti, 4 GB), it processes about 36. These speeds were measured with LM Studio; with llama-server, bge-m3 runs on the card thanks to the `-ngl 99` option in `breton.toml`. The full index takes about 1.6 GB.

## Personal dictionaries

- **`complements.tsv`** holds meanings and expressions that Apertium lacks or translates badly (`breton<TAB>french`). Its entries take priority over Apertium.
- **`variantes.tsv`** maps dialectal or older spellings to standard Breton (*peurunvan*) before the analysis.

The two files in the repository were built from the texts used to develop the project. You can extend them, or provide others with `--complements` and `--variantes`. This is one of the strengths of the approach: anyone can improve the translator by adding a line to a text file, without programming or retraining a model.

The scripts in `outils/complements/` help to enrich them. `generer_a_valider.py` lists the words of a text that Apertium does not know, and `integrer_validations.py` adds the proposals approved by a reviewer.

## Configuration

Everything specific to Breton and to the installation is gathered in **`breton.toml`**: languages, the Apertium pair and the folders where to find it, the server addresses, model files and llama-server options, the paths of the index and dictionaries, abbreviations to expand, and the instructions (prompts) given to the model. A prompt or a path can therefore be changed without touching the code.

A command-line option always takes precedence over the file. Relative paths in the file are resolved from the file's own folder.

To use another configuration, copy `breton.toml`, adapt it, then point to it:

```bash
python3 rag_breton.py --config my_config.toml phrase "Demat"
python3 interface_web.py --config my_config.toml
export RAG_CONFIG=my_config.toml      # or for the whole session
```

## Engine and language-pair module

The engine (search, dialogue with the model, review sheets) knows nothing about Breton. What is specific to a language lives in two places:

- **settings and prompts**, in the configuration file (`breton.toml`): Apertium pair, models, paths, abbreviations, prompts given to the model, shape of a word;
- **grammar rules**, in a language-pair module, `paires/br_fr/`: analysis and word-for-word gloss (`grammaire.py`), mutations, *kaout* forms and derived words (`morphologie.py`). These are programs, not settings.

The module is chosen in the configuration:

```toml
[langues]
module = "paires.br_fr"
```

The `paires.aucune` module contains no rules: the model then works with the hybrid search and, if there is one, the Apertium pair. It is the starting point for another language or a sector-specific RAG. The functions a language-pair module can provide are described in `paires/__init__.py`; missing ones are taken from the empty module.

## Choice of model

Qwen3.6-35B-A3B replaced Gemma 4 26B A4B as the default model after a comparison on two test sets, with the same aids (Apertium, memory, rules):

| Test set | Measure | Gemma 4 26B A4B | Qwen3.6-35B-A3B |
|---|---|---|---|
| ARBRES-Kenstur, 200 isolated sentences from several dialects (`--une-par-une`) | chrF | 41.5 | **46.9** |
| | BLEU | 15.6 | **22.2** |
| | COMET | 52.9 | **61.5** |
| *Kontañ kaoz*, extracts 6 and 7, 98 sentences of running text (`--par-lots 5 --memoire`) | chrF | 62.5 | **66.5** |
| | BLEU | 35.0 | **41.6** |
| | duration | 25 min 46 s | **18 min 06 s** |

Qwen is better at guessing words that Apertium does not know, especially dialectal forms. It generates a little more slowly than Gemma, but reads the context faster in batches: on running text, it finishes sooner. Measured on the tested configuration (2017 laptop, 4 GB card). All measurements are in [evaluation/resultats.md](evaluation/resultats.md) (in French).

Here are all the models tried on extracts 8 to 14 of *Kontañ kaoz* (336 lines never used for tuning), along with other translators. The "rag-breton" rows are in mixed mode, with `--par-lots 5 --memoire`:

| Tool | chrF | 95% interval | BLEU | COMET |
|---|---|---|---|---|
| Office public (online) | 66.7 | 65.2 – 68.3 | 44.0 | 81.8 |
| rag-breton, Qwen3.6-35B-A3B | 63.5 | 62.0 – 65.0 | 37.7 | 81.9 |
| rag-breton, Gemma 4 26B A4B | 60.0 | 58.5 – 61.5 | 33.5 | 77.0 |
| rag-breton, Qwen3.5-9B | 59.7 | 58.1 – 61.2 | 32.9 | 78.1 |
| rag-breton, Qwen3.5-4B | 56.4 | 54.8 – 57.9 | 29.4 | 75.7 |
| Loïc Grobol, `--grobol` | 55.7 | 53.9 – 57.3 | 31.1 | 73.1 |
| Kellag | 52.9 | 51.4 – 54.5 | 28.5 | 72.8 |
| Apertium alone | 49.4 | 48.1 – 50.7 | 18.8 | 59.2 |

chrF and BLEU measure similarity to the human translation, COMET rather the meaning. Qwen3.6-35B-A3B is the best local choice: it is on a par with the Office public for meaning, and slightly behind for wording. Qwen3.5-9B is roughly on a par with Gemma 4. Qwen3.5-4B and Loïc Grobol's model are too close to be told apart in chrF.

## Direct mode, without Apertium

The `phrase` command has two modes:

- **usual mode**: Apertium analyses the sentence, the script derives a French word-for-word gloss and grammar notes from it, and the model only sees this French;
- **direct mode** (`--direct`): the model sees the source sentence itself, followed by examples translated by a human, taken from the index by the hybrid search (4 per sentence, `--exemples N` to change). This is the classic translation RAG.

A third, **mixed** mode keeps the word-for-word gloss and the notes and adds the source sentence; the prompt (`legende_mixte`) says the gloss and notes win in case of disagreement. **It is the default mode** (`[traduction] mode` in `breton.toml`, `--mode` to change it): on extracts 8 to 14 of *Kontañ kaoz* (336 lines never used for tuning), it reaches a chrF of 59.0, against 55.7 for the usual mode and 47.2 for direct mode (measured with Gemma 4).

Direct mode is mandatory when the configuration has no `[apertium]` section: this is what allows the system to be used for a language pair without Apertium, provided there is a corpus of aligned sentences. Its prompts are in `breton.toml` (`systeme_direct`, `legende_direct`, `traduire_*_direct`).

```bash
python3 rag_breton.py phrase "$(cat texte.txt)" --par-lots 5 --direct
```

## m2m100 mode: Loïc Grobol's model, for small machines

With `--grobol` (or `--mode m2m100`), the translation is done by [m2m100_418M_br_fr](https://huggingface.co/lgrobol/m2m100_418M_br_fr), a small translation model by Loïc Grobol, under the MIT licence. It needs neither llama-server, nor the index, nor bge-m3. Apertium still provides the analysis and the word-for-word gloss, on screen and in the review sheet, but the model does not see them: it only receives the Breton sentence. The grammar rules and `complements.tsv` therefore do not improve its translation.

This model requires PyTorch, to be installed in a separate environment:

```bash
python3 -m venv ~/venv-grobol
~/venv-grobol/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
~/venv-grobol/bin/pip install transformers sentencepiece
```

Then, from the usual environment (`venv-rag-v2`):

```bash
python3 rag_breton.py phrase "$(cat texte.txt)" --grobol --sortie fiche.html
```

The first run downloads the model (about 2 GB); after that, everything works offline. The settings are in the `[m2m100]` section of `breton.toml`: model, Python environment, number of sentences translated together. To make it the default mode, write `mode = "m2m100"` in the `[traduction]` section. In the web interface, choose "Grobol" in the list of modes; in that case, run `python3 interface_web.py` directly, because `demarrerWeb.sh` also starts the chat model.

**When to use it?** On a Lenovo G700 (2-core Celeron 1000M, no AVX2, 8 GB of memory), we measured, for two short sentences:

| | Time per sentence |
|---|---|
| rag-breton with Qwen3.5-4B | 321 s |
| Grobol | 7.5 s |

Two sentences only give an order of magnitude. On the tested configuration (Acer Aspire 7, running on the CPU), the 336 lines of extracts 8 to 14 took 10 min 45 s, or 1.9 s per line, including the Apertium analysis.

On a small machine, it is therefore the recommended mode for plain translation: its quality is close to that of Qwen3.5-4B (see "Choice of model"). A chat model is still needed to take your personal dictionaries and the translation memory examples into account. When the machine allows it, mixed mode with Qwen3.6-35B-A3B remains preferable. Loïc Grobol's model was trained on ARBRES sentences, among others: do not evaluate it on that corpus.

### Qwen with Grobol's help

With `--avec-grobol`, Loïc Grobol's model first translates the text, then Qwen receives its translation among the other aids. The prompt (`legende_grobol`) tells it to use it for phrasing and unknown words, but to follow the word-for-word gloss and the notes in case of disagreement.

```bash
python3 rag_breton.py phrase "$(cat texte.txt)" --par-lots 5 --memoire --avec-grobol
```

Results with Qwen3.6-35B-A3B, `--par-lots 5 --memoire`, on extracts 8 to 14 of *Kontañ kaoz* (336 lines never used for tuning):

| | chrF | BLEU | COMET | bge-m3 cosine |
|---|---|---|---|---|
| Qwen without Grobol | 63.3 | 37.6 | 82.0 | 91.7 |
| **Qwen with Grobol** | **64.9** | **40.2** | 82.2 | 91.8 |
| Office public (online) | 66.7 | 44.0 | 81.8 | 91.6 |

Grobol's help improves the wording: the gain is significant in chrF and BLEU (sacrebleu paired test, p = 0.001). It does not measurably change the meaning: in COMET and cosine, the three rows are tied, with almost entirely overlapping intervals. The Office public remains 1.8 chrF points ahead. The runs without and with Grobol were made one after the other with the same code, which is why the score without Grobol differs slightly from the one in "Choice of model" (63.5).

This aid requires the `~/venv-grobol` environment described above, and adds about 2 seconds per sentence on the tested configuration, plus a slightly longer context for Qwen. It is therefore off by default. To enable it everywhere, including in the web interface, write `avec_grobol = true` in the `[traduction]` section of `breton.toml`; `--sans-grobol` turns it off for one command.

## Code organisation

```
rag_breton_preparation.py   build or extend the index
rag_breton.py               translate and search: mot, cherche, demande, phrase, fiche
interface_web.py            local web interface (FastAPI) for the phrase command
demarrer_serveurs.py        starts, checks or stops the llama-server servers
demarrerWeb.sh              starts the chat model server and the interface
breton.toml                 configuration: languages, Apertium, models, paths, prompts (Qwen)
breton-gemma.toml           the same, with Gemma 4 as chat model
complements.tsv             personal dictionary: meanings and expressions
variantes.tsv               dialectal spellings → standard Breton
commun/                     configuration, calls to Apertium, bge-m3 vectors, texts, choice of the language-pair module
paires/br_fr/               rules for Breton into French: grammar, mutations, derived words
paires/aucune/              empty language-pair module (no rules)
preparation/                reading the corpora, writing the index, Office data
traduction/                 search, memory, dialogue with the model, review sheets
outils/complements/         enriching complements.tsv and variantes.tsv
evaluation/                 scripts used to compare the translators
```

The grammar rules are in `paires/br_fr/grammaire.py`; the model prompts and the settings (servers, models, paths) in `breton.toml`.

## Other local Breton → French translators

Other projects made a different choice: fine-tuning a small translation model on Breton–French sentence pairs. These models have 418 million parameters (against 35 billion for Qwen3.6-35B-A3B, of which about 3 billion are active for each word) and take about 2 GB of memory. They run on an ordinary laptop, without a graphics card.

Feel free to make your own comparisons:

- **Kellag** (Breton → French), from Albert Murienne's [GweLLM](https://github.com/blackccpie/GweLLM) project: [amurienne/kellag-m2m100](https://huggingface.co/amurienne/kellag-m2m100). The same project also offers **Gallek**, for the other direction (French → Breton);
- **m2m100_418M_br_fr** by Loïc Grobol (Breton → French): [lgrobol/m2m100_418M_br_fr](https://huggingface.co/lgrobol/m2m100_418M_br_fr).

There are also online translators, such as the one of the [Office public de la langue bretonne](https://niverel.brezhoneg.bzh/fr/troer/) or [Apertium's](https://www.apertium.org/index.eng.html#?dir=bre-fra) (Breton → French only, the same engine as the one used here for the analysis), but the text to translate is then sent to their servers.

We compared several of these tools on two test sets: the scripts and results are in [evaluation/](evaluation/) (in French).

## Related project

[Apertium2iramuteq-breton](https://github.com/Anakeyn/Apertium2iramuteq-breton): a Breton dictionary for the text analysis software IRaMuTeQ, also derived from Apertium.

## Licence

Code and personal dictionaries: **GPL-3.0-or-later**, © 2026 Anakeyn – Pierre Rouarch. See [LICENSE](LICENSE).

Apertium and apertium-br-fr (GPL 2), llama.cpp (MIT), Qwen3.6 and Gemma 4 (Apache 2.0), bge-m3 (MIT) and Loïc Grobol's m2m100_418M_br_fr (MIT) are dependencies installed separately, under their own licences. Files derived from the Office's data (`korpus_oplb.tsv`, `toponymes.tsv`) remain under the ODbL licence.

## Sources and citations

- Leipzig Corpora Collection (2021): *Breton Wikipedia corpus based on material from 2021*. D. Goldhahn, T. Eckart and U. Quasthoff (2012), *Building Large Monolingual Dictionaries at the Leipzig Corpora Collection: From 100 to 200 Languages*, LREC'12.
- gweltou (Gweltaz DG), [wikipedia-br-20240325](https://huggingface.co/datasets/gweltou/wikipedia-br-20240325), Hugging Face.
- Office public de la langue bretonne: [breton-french-corpus](https://github.com/Ofis-publik-ar-brezhoneg/breton-french-corpus) (CC BY 4.0), [open data](https://www.fr.brezhoneg.bzh/212-donnees-libres-de-droits.htm) (ODbL).
- Tatoeba, via OPUS: J. Tiedemann (2012), *Parallel Data, Tools and Interfaces in OPUS*, LREC'12.
- [Bretagne](https://huggingface.co/Bretagne) organisation on Hugging Face, "BR - Traduction (propre)" collection; Wikimedia [Content Translation](https://www.mediawiki.org/wiki/Content_translation); GATITOS: A. Jones et al. (2023), *Bilex Rx: Lexical Data Augmentation for Massively Multilingual Machine Translation*, arXiv:2303.15265.
- [Apertium](https://www.apertium.org) and [apertium-br-fr](https://github.com/apertium/apertium-br-fr).
- Yann-Bêr Rivalin and Mélanie Jouitteau (2026), *Kontan-kaoz* [dataset], Zenodo. [doi.org/10.5281/zenodo.18220727](https://doi.org/10.5281/zenodo.18220727)
