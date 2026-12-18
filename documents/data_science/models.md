# Model Guide and Evaluation Protocols

This guide separates **offline experiments** in `data_science/notebooks/` from **live scoring** in `backend/app/ml_service.py`. Each method links to its notebook record for artifacts and implementation detail. Scores below are values recorded in notebook outputs, not results of a new training run.

## Data and evaluation design

The historical TMDB metadata snapshot, credits, and keywords were joined with IMDb enrichment and MovieLens links. The resulting `master_movies.parquet` has 45,433 catalog rows. MovieLens explicit ratings were split by timestamp: 20,720,316 ratings before 2015 for training, 1,913,720 ratings in 2015 for validation, and 3,390,253 ratings from 2016 onward for a held-out test partition. The reported modeling results mainly use **validation**, not the final test partition. [Preprocessing](04_preprocessing.md) documents the joins and fields.

For rating-prediction comparisons in Notebooks 06–08, 200 users were sampled with seed 42 from users having at least 50 training ratings and 5 validation ratings. Predictions for their validation pairs were measured using RMSE and MAE. The FunkSVD and SVD top-10 evaluation used 199 of these users with at least one held-out movie rated 4.0 or higher. It excluded training-seen movies and measured Precision@10, Recall@10, NDCG@10, and Hit Rate@10. Later retraining scripts independently construct a qualifying-user sample with a different sampling operation; treat cross-version error comparisons as indicative rather than a controlled paired experiment. These protocols favor established users and do not estimate new-account quality.

The content experiment uses a different task: a recommended movie counts as relevant when it shares at least one genre with a seed. This **genre-overlap proxy** is not a human relevance judgment and cannot be compared numerically with rating RMSE. The notebook hybrid's 5,000-pair sample is also separate from the 200-user protocol. Its Ridge result is in-sample on the same pairs used to fit it.

| Metric | Meaning | Better direction |
|---|---|---|
| RMSE / MAE | Error between predicted and observed 0.5–5.0 ratings; RMSE penalizes large errors more | Lower |
| Precision@10 | Fraction of ten recommended movies labeled relevant | Higher |
| Recall@10 | Fraction of a user's relevant held-out movies recovered in ten results | Higher |
| NDCG@10 | Position-aware gain, normalized by the best possible ordering | Higher |
| Hit Rate@10 | Fraction of users with at least one relevant movie in the top ten | Higher |

## Content-based retrieval: TF-IDF

**Mechanism.** Each movie becomes a sparse TF-IDF vector of its overview, genres, director, top three cast members, and keywords. Cosine similarity ranks movies near one or more seed films. IDF reduces the influence of common tokens; bigrams capture phrases. The notebook optionally reranks by `0.70 × cosine + 0.30 × normalized Bayesian score` and filters candidates below 50 votes. The deployed favorite-film path averages cosine similarity across up to five usable seeds; the general recommended path uses content as one signal in a larger blend. It does not apply the notebook's 70/30 reranker.

**Training data and settings.** TF-IDF is fitted to `content_soup` for 45,433 master catalog movies, without using MovieLens ratings. The saved configuration uses word unigrams and bigrams, 30,000 maximum features, `min_df=2`, sublinear term frequency, English stop words, Unicode accent stripping, and a word token pattern. A full pairwise similarity matrix is not stored; similarity is calculated against the sparse matrix when requested.

**Evaluation and tuning.** Across 500 eligible seed movies, cosine-only Precision@5/10/20 was **0.7172 / 0.6990 / 0.6885**. Quality reranking yielded **0.7020 / 0.6796 / 0.6598**. A separate 200-seed sensitivity sweep tried unigrams (P@10 **0.6760**), 10,000 features (**0.6630**), unigrams+bigrams at 30,000 features (**0.6535**), and no sublinear TF (**0.6255**). The sweep code omits the saved model's English stop-word setting and uses a different sampling/retrieval procedure; its scores are not a like-for-like estimate of the saved model's 0.6990 result. See [content model](05_content_based.md).

## Statistical popularity prior

**Mechanism.** The preprocessing notebook computes a vote-smoothed score `B = (C·m + R·v) / (m + v)`, with catalog mean `C`, movie rating `R`, vote count `v`, and `m=100`. IMDb rating/votes are preferred when available, with TMDB snapshot values as fallback. Low-vote films are pulled toward the catalog mean. The score supplies a quality prior and candidate source; it is not a user-trained collaborative model.

**Evaluation.** The notebooks do not report a standalone held-out predictive metric for this prior. Its contribution appears inside content reranking and the hybrid experiments. The deployed `/movies/trending` route uses a **different** local formula, `vote_average × vote_count^0.4`, after filtering movies with more than 100 votes. This distinction matters when comparing notebook and application rankings. See [preprocessing](04_preprocessing.md) and [hybrid model](09_hybrid_model.md).

## Memory-based collaborative filtering

**User-based CF.** Represent each user by the movies they rated. Cosine similarity identifies the 50 nearest users; a candidate rating is a similarity-weighted average of neighbors who rated that movie. It needs a target user present in the training matrix. Validation RMSE was **0.9653**, MAE **0.7230**; approximate query time was **332 ms** in the notebook environment.

**Item-based CF.** Represent each movie by its ratings across users. For each movie a user rated, compare it with other movies; use the 30 nearest items and the user's known ratings to estimate candidates. Validation RMSE was **0.9647**, MAE **0.7175**; approximate query time was **1,300 ms** without precomputed similarities.

Both methods use the sparse MovieLens training matrix and the same 200-user validation protocol. Their neighbor counts were selected for baseline experiments, not established by a broad sweep. They are **offline baselines**, not live ranking components. The administration center uses cosine similarity on the user-item matrix only for nearest-user diagnostics. See [collaborative filtering](06_collaborative_filtering.md).

## Latent-factor models

**TruncatedSVD.** A sparse user-item matrix is projected into 100 latent dimensions (`random_state=42`). Global-mean and user-mean centering were compared, subtracting means only from observed ratings and adding them back after reconstruction. User-mean centering improved validation RMSE from **0.9868** to **0.9582** (MAE **0.7109**). In the 199-user ranking evaluation, user-mean SVD reached Precision@10 **0.0945**, Recall@10 **0.0499**, NDCG@10 **0.1123**, Hit Rate@10 **0.4975**. It remains an offline baseline.

**FunkSVD.** Predict a rating with `global mean + user bias + item bias + user factor · item factor`. SGD updates only observed training ratings. The notebook used 50 factors, regularization **0.02**, seed **42**, 20 epochs at learning rate **0.005**, then 10 more at **0.0025**. Validation RMSE/MAE improved from **0.7644 / 0.5670** at 20 epochs to **0.7600 / 0.5627** at 30. Its Precision@10 / Recall@10 / NDCG@10 / Hit Rate@10 were **0.0709 / 0.0448 / 0.0851 / 0.3970**. The root `models/funksvd_model.pkl` is this 50-factor, 30-epoch version and is a live score only when the application account maps to a MovieLens user in the artifact; candidates outside the item map receive a global-mean fallback before normalization.

The later v2 retraining script tried **100 factors**, regularization **0.04**, and **40 + 15 epochs** at learning rates **0.005 / 0.00125**. Its local `models/v2/` artifact is not present here. A v3 run returned to **50 factors**, regularization **0.02**, and trained **80 + 20 epochs** at **0.005 / 0.00125**. The staged `models/v3/funksvd_eval_metrics.pkl` records RMSE/MAE **0.7664 / 0.5668**, NDCG@10 **0.0367**, and Hit Rate@10 **0.2362**. The v3 artifact is in `models/v3/`, not the root artifact loaded by the API. Longer training did not improve the recorded evaluation. These later experiments come from `scripts/retrain_funksvd.py` and `scripts/retrain_funksvd_v3.py`.

**NMF.** Nonnegative factorization used 100 components, random initialization, seed 42, `max_iter=200`, and `alpha_W=alpha_H=0.01`. Missing entries represented as zero compress reconstructed ratings, so the notebook added a fitted global offset of **2.5868**. Calibrated validation RMSE/MAE were **1.0937 / 0.8958**. It is an offline comparison, not a live scorer. See [matrix factorization](07_matrix_factorization.md).

FunkSVD had the lowest rating error in this comparison, while user-mean SVD ranked top-10 held-out likes better. Rating error alone is therefore insufficient to select a ranking model.

## Neural collaborative filtering: NeuMF

**Mechanism.** A generalized matrix-factorization branch multiplies user/item embeddings. A separate branch concatenates another pair of embeddings, passes them through ReLU/dropout layers, then concatenates both branches for a linear output. `0.5 + 4.5 × sigmoid(output)` bounds predicted ratings to 0.5–5.0. The notebook v1 uses 32-dimensional GMF embeddings, 64-dimensional MLP embeddings, and hidden layers of 128, 64, and 32; later artifacts use smaller architectures.

**Training and tuning.** The final run used all 20,720,316 training ratings, batch size **4,096**, dropout **0.2**, Adam learning rate **0.0005**, weight decay **0.0001**, and 10 epochs. `ReduceLROnPlateau` halved the rate after three non-improving epochs. The notebook describes an earlier 2-million-row sample that overfit, and a previous learning rate **0.001** with lower regularization; it does not provide a complete controlled grid of those earlier settings. Validation during training used a 500,000-row sample. The best sampled validation RMSE was **0.9996 at epoch 3**; the best state was restored. On the separate 200-user protocol, NeuMF RMSE/MAE were **1.0725 / 0.8078** across 14,956 predictions.

**Later versions.** The root `models/ncf_config.pkl` and `models/ncf_eval_metrics.pkl` identify **v2** as the local serving artifact: 16-dimensional GMF, 32-dimensional MLP, hidden layers `[64, 32]`, dropout **0.4**, batch size **2,048**, Adam learning rate **0.0005**, weight decay **0.005**, and **25** trained epochs. Its recorded qualifying-user RMSE/MAE are **0.8543 / 0.6452**. A staged **v3** artifact under `models/v3/` uses dimensions **24 / 48**, hidden layers `[96, 48]`, dropout **0.3**, batch size **2,048**, weight decay **0.001**, and **40** epochs; its metric file reports **0.7992 / 0.6021**. The v2 and v3 scripts sample validation users independently from the notebook v1, so these numbers are not a strict paired improvement estimate. Source: `scripts/retrain_neumf.py`, `scripts/retrain_neumf_v3.py`, and their saved metric/config files.

**Serving.** The backend loads root-level PyTorch weights/config/encoders optionally; it does not read `models/v3/` by default. NeuMF scores require both a mapped MovieLens user and an encoded movie. If the artifact cannot load, the pipeline continues without it. A local artifact-load check succeeded, but each deployment's availability and artifact version should be checked through its files and admin inventory. See [neural model](08_neural_network.md).

## Hybrid models and live ranking

The **notebook weighted blend** normalizes available FunkSVD, NeuMF, popularity, and optional content scores. Its default weights are **0.45 / 0.30 / 0.15 / 0.10**. A switching variant uses history thresholds of 20 and 5 ratings to change weights, and increases content weight when a seed title is provided. The notebook evaluates rating error using only FunkSVD and NeuMF predictions (renormalized to 0.60/0.40), because popularity and content are ranking signals. On its separate 5,000 validation pairs, this blend reported RMSE **1.0064**, MAE **0.7870**. This experiment predates the later v2/v3 NeuMF artifacts.

The **Ridge meta-learner** uses FunkSVD prediction, NeuMF prediction, and Bayesian popularity as features with `alpha=1.0`. It reported RMSE **0.9833**, MAE **0.7533**, but both fitting and evaluation used the same 5,000 validation pairs. Treat these as an in-sample diagnostic, not evidence of generalization. Neither this Ridge model nor its saved pickle is used by the Flask inference path.

The **deployed hybrid** builds a 400-item diversified candidate pool by default, excludes watched titles, and scores each candidate with whichever of popularity, TF-IDF content, genre overlap, FunkSVD, and NeuMF are usable. It normalizes component scores over the pool and selects weights based on signal availability. For an unmapped user with both content and genre signals, weights are 0.10 popularity, 0.55 content, and 0.35 genre; with only content they are 0.15/0.85; with only genre they are 0.30/0.70. For mapped users, configured collaborative weights join smaller popularity, content, and genre terms. These live weights and candidates are **not the notebook experiment** and have no separately reported online ranking score. The `genreBoost` admin field is stored but the current scorer uses fixed genre coefficients; changing that field alone does not change recommendations. See [hybrid experiment](09_hybrid_model.md) and [inference architecture](../architecture/system_architecture.md#recommendation-inference).

## What the results do not establish

- The final 2016+ test partition was created but most reported results are validation results.
- Content precision rewards shared genres; it does not measure user satisfaction or diversity.
- The 200-user protocol excludes sparse and new users, which are the main audience for the application's cold-start path.
- New films and new application accounts are outside trained collaborative mappings until artifacts are rebuilt and deployed.
- The live hybrid has no reported A/B test or held-out evaluation of the complete served ranking.

For reproducibility, use the notebook source and saved output alongside these summaries. [Research documentation index](../README.md) lists the full study sequence.
