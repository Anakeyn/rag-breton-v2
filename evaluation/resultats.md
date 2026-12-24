# Résultats des évaluations de la V2

Toutes les mesures de rag-breton-v2, avec leurs réglages. Les résultats de la première version sont dans [README.md](README.md), avec la description des scripts et des textes.

**Comment lire ces tableaux**

- **chrF** et **BLEU** mesurent la ressemblance avec la traduction humaine, donc surtout la formulation. **COMET** et le **cosinus bge-m3** mesurent plutôt le sens. Tous vont de 0 à 100.
- Un tableau porte sur un seul texte : **les scores d'un tableau ne se comparent pas à ceux d'un autre**.
- Deux outils dont les intervalles à 95 % se recouvrent largement ne peuvent pas être départagés sur ce texte.
- Machine : portable Acer Aspire 7 de 2017 (Intel Core i5 à 4 cœurs, 32 Go de mémoire, GTX 1050 Ti 4 Go), sauf mention contraire.
- Mesures de décembre 2026. Sauf mention contraire, rag-breton est en mode mixte.

## *Kontañ kaoz*, extraits 8 à 14

336 lignes de texte suivi, **jamais utilisées pour les réglages** : c'est le tableau de référence. rag-breton est lancé avec `--par-lots 5 --memoire`.

| Outil | chrF | Intervalle | BLEU | Intervalle | COMET | Cosinus |
|---|---|---|---|---|---|---|
| Office public (en ligne) | 66,7 | 65,2 – 68,3 | 44,0 | 41,4 – 46,3 | 81,8 | 91,6 |
| **rag-breton, Qwen3.6-35B-A3B avec Grobol** | **64,9** | 63,3 – 66,4 | **40,2** | 37,7 – 42,5 | **82,2** | **91,8** |
| rag-breton, Qwen3.6-35B-A3B sans Grobol | 63,3 | 61,8 – 64,9 | 37,6 | 35,2 – 39,9 | 82,0 | 91,7 |
| rag-breton, Gemma 4 26B A4B | 60,0 | 58,5 – 61,5 | 33,5 | 31,1 – 35,7 | 77,0 | 89,6 |
| rag-breton, Qwen3.5-9B | 59,7 | 58,1 – 61,2 | 32,9 | 30,8 – 35,0 | 78,1 | 90,0 |
| rag-breton, Qwen3.5-4B | 56,4 | 54,8 – 57,9 | 29,4 | 27,1 – 31,5 | 75,7 | 88,3 |
| Grobol | 55,7 | 53,9 – 57,3 | 31,1 | 28,7 – 33,3 | 73,1 | 86,4 |
| Kellag | 52,9 | 51,4 – 54,5 | 28,5 | 26,4 – 30,6 | 72,8 | 85,6 |
| Apertium seul | 49,4 | 48,1 – 50,7 | 18,8 | 16,9 – 20,4 | 59,2 | 83,9 |

- **L'aide de Grobol** (`--avec-grobol`) apporte 1,6 point de chrF et 2,6 de BLEU. Le gain est significatif (test apparié de sacrebleu, p = 0,001 pour les deux). Le sens ne change pas de façon mesurable.
- **Face à l'Office public**, rag-breton est à égalité sur le sens et en retrait sur la formulation : 1,8 point de chrF avec l'aide de Grobol, 3,4 sans elle.
- Un premier passage de Qwen3.6-35B-A3B sans Grobol avait donné 63,5 de chrF et 37,7 de BLEU, soit un écart de 0,2 et 0,1 point entre deux passages.

## *Kontañ kaoz*, extraits 6 et 7

98 lignes de texte suivi, **utilisées pour les réglages** : les scores de rag-breton y sont donc un peu optimistes. Mêmes options.

| Outil | chrF | Intervalle | BLEU | Intervalle |
|---|---|---|---|---|
| **rag-breton, Qwen3.6-35B-A3B avec Grobol** | **68,0** | 65,3 – 70,6 | **43,7** | 39,8 – 48,1 |
| Office public (en ligne) | 67,9 | | | |
| rag-breton, Qwen3.6-35B-A3B sans Grobol | 66,5 | 63,9 – 68,6 | 40,8 | 37,3 – 44,2 |
| rag-breton, Gemma 4 26B A4B | 62,5 | | 35,0 | |
| Grobol | 58,1 | 55,7 – 60,3 | 32,8 | 29,4 – 35,9 |
| MADLAD-400 3B, non spécialisé | 34,2 | 29,2 – 39,8 | 10,6 | 7,0 – 15,6 |

- L'aide de Grobol apporte 1,5 point de chrF (p = 0,054) et 2,9 de BLEU (p = 0,012).
- **MADLAD-400 3B**, modèle de traduction multilingue de Google, est essayé tel quel, sans entraînement sur le breton. Il traduit bien certaines phrases et en invente d'autres, en français correct. Il est pourtant sept fois plus gros que le modèle de Loïc Grobol : la spécialisation en breton compte ici plus que la taille.

## ARBRES, phrases isolées

200 phrases de plusieurs dialectes, tirées au sort (graine 42) et traduites une par une (`--une-par-une`).

| Outil | chrF | BLEU | COMET | Cosinus | Identiques à la référence |
|---|---|---|---|---|---|
| Kellag (entraîné sur ces phrases) | 90,5 | 85,0 | 90,2 | 96,5 | 76 % |
| Office public (en ligne) | 56,9 | 34,4 | 69,4 | 86,2 | 8 % |
| Grobol (entraîné en partie sur ces phrases) | 56,2 | 38,1 | 67,2 | 83,8 | 14 % |
| rag-breton, Qwen3.6-35B-A3B | 46,9 | 22,2 | 61,5 | 80,2 | 4 % |
| rag-breton, Gemma 4 26B A4B | 41,5 | 15,6 | 52,9 | 76,1 | 0 % |
| Apertium seul | 34,3 | 9,2 | 43,7 | 72,1 | 0 % |

**Attention :** Grobol et Kellag ont été entraînés sur des phrases d'ARBRES. Leurs scores ne sont pas comparables à ceux des autres outils. Pour la même raison, `--avec-grobol` ne doit pas être évalué ici.

chrF par dialecte :

| Outil | Cornouaillais | Léonard | Standard | Trégorrois | Vannetais |
|---|---|---|---|---|---|
| Office public | 52,8 | 60,7 | 56,5 | 53,7 | 61,2 |
| rag-breton, Qwen3.6-35B-A3B | 42,0 | 51,7 | 53,2 | 43,2 | 42,2 |
| rag-breton, Gemma 4 26B A4B | 37,9 | 43,8 | 47,7 | 40,7 | 39,9 |
| Apertium seul | 31,4 | 37,6 | 39,1 | 31,3 | 33,5 |

## Modes de traduction

Extraits 8 à 14, avec Gemma 4 26B A4B, chrF :

| Mode | chrF |
|---|---|
| mixte | 59,0 |
| habituel | 55,7 |
| direct | 47,2 |

## Durées

| Outil | Texte | Durée totale | Par ligne |
|---|---|---|---|
| Grobol (`--grobol`) | extraits 8 à 14 | 10 min 45 s | 1,9 s |
| rag-breton, Qwen3.5-4B | extraits 8 à 14 | 28 min | 5 s |
| rag-breton, Qwen3.6-35B-A3B sans Grobol | extraits 8 à 14 | 60 min 21 s | 10,8 s |
| rag-breton, Gemma 4 26B A4B | extraits 8 à 14 | environ 80 min | 14 s |
| rag-breton, Qwen3.5-9B | extraits 8 à 14 | 3 h 09 min | 34 s |
| rag-breton, Qwen3.6-35B-A3B avec Grobol | extraits 6 et 7 | 23 min 11 s | 14,2 s |
| MADLAD-400 3B | extraits 6 et 7 | 44 min 28 s | 27,2 s |

Qwen3.5-9B ne tient pas dans une carte de 4 Go : il irait plus vite avec une carte plus grande. Grobol et MADLAD calculent sur le processeur.

Sur un Lenovo G700 (Celeron 1000M à 2 cœurs, sans AVX2, 8 Go), pour deux phrases courtes seulement : 7,5 s par phrase avec Grobol, 321 s avec Qwen3.5-4B.
