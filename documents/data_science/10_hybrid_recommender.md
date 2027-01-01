# The serving hybrid: EASE + Mult-VAE + recency

This is what the application uses for an account that is not linked to a MovieLens user and has liked at least one film the model knows. It replaced the earlier blend's content-and-genre ranking for those accounts, and NeuMF was removed from serving.

## Why the change

Measured offline for a new user, the previous live ranker scored below a plain list of recently popular films. NeuMF could not help: it needs an embedding learned for the user in training, so it never ran for someone who had just signed up.

## The model

```
score = EASE + w_vae * Mult-VAE + w_recent * recent popularity
```

| Part | What it is | What it learns |
|---|---|---|
| EASE | A linear item-to-item model with a closed-form solution | Which films are liked together |
| Mult-VAE | A variational autoencoder with a multinomial likelihood (600 hidden, 200 latent units) | A taste profile from any set of liked films |
| Recency | `log(1 + training ratings since 2014)` | What people watched most recently in the training data, which ends in 2014 |

Each part is scaled to 0..1 before the weighted sum. Neither model uses a user ID. A chosen genre adds a boost on top (`genreBoost`, set by the administrator), and a language choice filters all films before the top N is taken.

Settings: ratings of 4 or higher count as a like; co-liking is learned from 2010 onwards; films need 20 ratings in the training split (12,951 films); EASE keeps the 200 strongest weights per film.

## Evaluation

New-user protocol: users from the validation and test splits who never appear in training give their first 5 liked films; the rest of their liked films are the target. 4,000 users, half to tune every choice, half to report. NDCG@10 with a 95% bootstrap interval, from [hybrid_results.json](hybrid_results.json).

| Ranker | NDCG@10 | Hit@10 |
|---|---|---|
| Most popular, all time | 0.230 (0.219 to 0.240) | 0.71 |
| Most popular since 2014 | 0.325 (0.313 to 0.336) | 0.81 |
| EASE + recency | 0.364 (0.353 to 0.375) | 0.88 |
| **EASE + Mult-VAE + recency** | **0.373 (0.362 to 0.384)** | 0.88 |

- The hybrid beats EASE + recency by 0.009 (0.005 to 0.013). Three training seeds gave 0.372 to 0.374.
- Mult-VAE with recency but without EASE scored 0.353 in a one-off check, below EASE + recency. The two make different mistakes, so the sum beats both.
- The NumPy serving code reproduces the training-time score exactly (0.373).

### Limits

- Offline only. Nothing here shows that people click or enjoy more.
- The hit rate did not improve over EASE alone; the gain is in ordering.
- The test split had already been looked at in earlier experiments, and the neural weight was tuned at the top of its search range.
- The genre boost and language filter are not part of this evaluation.
- Films with fewer than 20 training ratings can never be recommended by it, which includes every film released after the training data ends (2014). Favorite-film text similarity (TF-IDF) still covers the favorites row.
- "Popular" means popular up to the end of 2014.

## Serving

| | |
|---|---|
| Model file | `models/hybrid_model.npz`, about 40 MB, plain arrays (no pickle) |
| Code | `backend/app/hybrid.py`, NumPy and SciPy only |
| Scoring time | median 36 ms per request on a laptop |
| Memory | about 80 MB of arrays; the whole backend held about 580 MB, down from about 1.4 GB with PyTorch loaded |

Each result carries the liked film that contributed most through EASE, shown as "Because you liked …".

## Retraining and releasing

Training writes the model, [hybrid_results.json](hybrid_results.json), and the landing page's copy in `frontend/src/content/modelResults.json`.

```
python scripts/train_hybrid.py --seeds 0 1 2     # needs PyTorch; minutes on a GPU
python scripts/upload_models_hf.py --tag serving-YYYY-MM-DD
git add backend/models.sha256 backend/models.revision
```

The upload puts every served file in one commit of the private model repository and writes that commit and the checksums into the two files. Merging them releases the model: on deploy, `deploy/fetch-models.sh` downloads whatever differs and stops the deploy if any file cannot be verified, so the server never runs a mix of versions. Check `model` in `/health` against `backend/models.sha256` afterwards. With no usable model file the application falls back to the content-and-popularity ranking, and `/health` reports `"recommender": "fallback"`.
