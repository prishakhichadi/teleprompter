# 0003. model2vec potion-base-32M for script matching

- Status: Accepted
- Date: 2026-12-10

## Context

Each transcribed phrase is compared with every point in the deck (notes,
script sentences, slide bullets as aliases). Paraphrase must still match, and
ad-libs must not. The prototype used sentence-transformers MiniLM on PyTorch,
which dominated memory (~2 GB footprint) and startup time.

## Benchmark

Pre-screen on 41 labelled paraphrase pairs (top-1 accuracy, margin between
the right point and the best wrong one, highest similarity of an ad-lib):

| Model | Top-1 | Margin | Ad-lib max | Notes |
|---|---|---|---|---|
| MiniLM-L6 (sentence-transformers) | 40/41 | 0.406 | 0.35 | needs PyTorch |
| MiniLM-L6 (fastembed ONNX) | 40/41 | – | – | 3.5 ms encode |
| bge-small-en | 39/41 | 0.259 | – | |
| arctic-embed-xs | 38/41 | – | – | |
| multilingual MiniLM | 40/41 | – | – | 730 MB |
| potion-base-8M | 39/41 | 0.414 | 0.29 | |
| potion-retrieval-32M | 39/41 | 0.489 | 0.13 | 41/41 within slide |

Full six-talk eval (`eval/run_eval.py`, best overall score, then sync position
accuracy / alert precision / alert recall):

| Model | Score | Position | Precision | Recall |
|---|---|---|---|---|
| **potion-base-32M** | **0.936** | **98.8 %** | **0.94** | **0.94** |
| bge-small-en | 0.918 | – | – | 0.81 |
| potion-retrieval-32M | 0.919 | – | – | – |
| potion-base-8M | 0.913 | – | – | – |
| MiniLM-L6 | 0.913 | – | – | – |

## Decision

Use **model2vec `minishlab/potion-base-32M`** (~125 MB download, ~2 ms per
encode; the benchmark process peaked at 358 MB RSS). It
scored best on the end-to-end eval and needs only NumPy at run time.
Non-English presentations use `potion-multilingual-128M`.

Deck embeddings are cached on disk by content hash, so reopening a deck is
instant.

## Consequences

- PyTorch is gone from the dependency tree.
- Static embeddings are weaker on long, compositional sentences; the tracker
  compensates with phrasings (bullets as aliases) and position priors (ADR 0004).
- The eval has six talks and two held-out decks; the score could still be
  overfit to this set. More real recordings are the next improvement.
