# Notebook 09: Hybrid Recommendation

Notebook: `data_science/notebooks/09_hybrid_model.ipynb`

## Objective

Combine rating prediction, content similarity, and popularity so the system can return useful candidates across warm-user and cold-start conditions.

## Signals

| Signal | Source | Function |
|---|---|---|
| FunkSVD | Notebook 07 | Personalized rating estimate |
| NeuMF | Notebook 08 | Nonlinear rating estimate |
| Content similarity | Notebook 05 | Seed-title relevance |
| Bayesian popularity | Notebook 04 | Confidence-aware prior |

The weighted ranking normalizes component scores because the source models operate on different scales. The separate Ridge experiment instead uses its three raw feature values.

## Strategies

### Weighted blend

The notebook defines default weights of 0.45 for FunkSVD, 0.30 for NeuMF, 0.15 for popularity, and 0.10 for content similarity. Missing signals are removed and the remaining weights are normalized.

### Switching hybrid

The ranking profile changes with user history:

| History | Primary behavior |
|---|---|
| At least 20 ratings | Collaborative signals dominate |
| 5 to 19 ratings | Balanced collaborative and fallback signals |
| Fewer than 5 ratings | Popularity and content dominate |
| Seed movie supplied | Content weight increases |

### Ridge meta-learner

A Ridge regression model with `alpha=1.0` was fit to 5,000 validation pairs using FunkSVD prediction, NeuMF prediction, and Bayesian popularity as features. It was evaluated on the same pairs, so its error is in-sample and does not establish generalization.

## Validation

| Model | RMSE | MAE |
|---|---:|---:|
| Ridge meta-learner | 0.9833 | 0.7533 |
| Weighted rating blend | 1.0064 | 0.7870 |

The learned Ridge coefficients were 0.2803 for FunkSVD, 0.5524 for NeuMF, and 0.1494 for popularity, with an intercept of -0.4711.

These values use a random 5,000-pair validation sample and should not be compared directly with the 200-user model table. Popularity and content are ranking signals, so the weighted RMSE calculation uses only FunkSVD and NeuMF rating predictions with weights 0.60 and 0.40. The notebook experiment predates later NeuMF retraining; its metrics do not describe the current root-level v2 artifact.

## Candidate generation

The notebook builds a pool of up to 500 Bayesian-ranked movies, removes movies already seen by the user, and scores only the remaining candidates. This limits online work while maintaining a broad high-confidence pool.

## Artifacts

| Artifact | Purpose |
|---|---|
| `hybrid_meta_learner.pkl` | Fitted Ridge model |
| `hybrid_eval_metrics.pkl` | Weighted and meta-model metrics |
| `hybrid_final_comparison.png` | Experiment comparison figure |

## Application relationship

The notebook's hybrid is a research experiment. The application ranks new users with the [EASE + Mult-VAE hybrid](10_hybrid_recommender.md), and accounts linked to a MovieLens user with a blend of FunkSVD, TF-IDF, genre and popularity signals. An account with no liked film the hybrid knows gets the TF-IDF, genre and popularity part of that blend. NeuMF and the Ridge model are not served.

## Limitations

- **The content signal never fired in this notebook.** Notebook 05 saves title keys in lower case and notebook 09 looks them up with the original case, so seeded and unseeded results are identical. The reported hybrid numbers do not include content similarity.
- **The popularity weights were searched with two missing (`NaN`) Bayesian scores**, so treat that search as unreliable.
- The hybrid experiment and individual models use different evaluation samples.
- Coverage improves, but diversity, novelty, calibration, and fairness are not measured.
- Candidate generation begins with popularity and can reinforce popularity bias.
- The meta-learner uses a small validation sample and has not been evaluated on the final test partition.

Return to the [documentation index](../README.md).
