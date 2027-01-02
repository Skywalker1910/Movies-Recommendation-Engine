# Notebook 05: Content-Based Filtering

Notebook: `data_science/notebooks/05_content_based.ipynb`

## Objective

Retrieve movies similar to a seed title without requiring user history. This model also provides a cold-start path for the hybrid system.

## What the application serves

The notebook below is the study. Since January 2027 the application builds its features from [Wikidata](https://www.wikidata.org) facts (CC0) instead, with `scripts/fetch_wikidata.py` and `scripts/build_content_features.py`: genre, director, cast, writer, composer, subject, series, company, country, language, source work, setting and short description. Genre, director and series count twice. Rows are matched to films by ID (`content_ids.npy`), which also ends the mix-up between films that share a title.

Judged by MovieLens viewers, ranking from a user's liked films:

| Features | NDCG@10, 2015 | NDCG@10, 2016 to 2017 | Liked together with their 10 nearest films | Films without features |
|---|---|---|---|---|
| Earlier, from TMDB details | 0.0139 | 0.0100 | 0.092 | 115 |
| Wikidata | 0.0179 | 0.0156 | 0.107 | 2,536 |

The weighting was chosen on 2015. Both are weak rankers on their own; their job is "similar films". The third column is the mean cosine similarity between the sets of people who liked a film and each of its ten nearest neighbours, over the most liked films.

## Representation

The model fits TF-IDF to the `content_soup` field from the master catalog. The soup contains overview, normalized genres, director, top-three cast names, and keywords. It does not learn from user ratings.

| Parameter | Value |
|---|---|
| N-grams | Unigrams and bigrams |
| Maximum features | 30,000 |
| Minimum document frequency | 2 |
| Term frequency | Sublinear |
| Stop words | English |
| Accent handling | Unicode stripping |
| Analyzer | Word tokens |

The resulting sparse matrix has shape 45,433 by 30,000. Similarity is computed on demand with cosine similarity instead of materializing a full pairwise matrix.

## Ranking

The default retrieval score is cosine similarity. An optional quality-aware variant reranks a larger candidate set with:

```text
final_score = 0.70 * similarity + 0.30 * normalized_bayesian_score
```

This tradeoff favors recognizable, well-supported movies but slightly reduces the genre-overlap metric.

## Evaluation

Five hundred eligible seed movies were sampled with seed 42. A recommendation counts as relevant when it shares at least one genre with its seed; this is a proxy rather than a user judgment. The notebook uses a minimum of 50 votes for retrieval.

| Configuration | Precision@5 | Precision@10 | Precision@20 |
|---|---:|---:|---:|
| Cosine similarity | 0.7172 | 0.6990 | 0.6885 |
| Quality reranking | 0.7020 | 0.6796 | 0.6598 |

The separate sensitivity sweep used the first 200 sampled titles. Its code omits the fitted model's English stop-word setting and uses a different retrieval procedure, so its values should not be compared directly with the 500-seed table.

| Configuration | Precision@10 |
|---|---:|
| Unigrams, 30,000 features, sublinear TF | 0.6760 |
| Unigrams and bigrams, 10,000 features, sublinear TF | 0.6630 |
| Unigrams and bigrams, 30,000 features, sublinear TF | 0.6535 |
| Unigrams and bigrams, 30,000 features, raw TF | 0.6255 |

The Flask favorites path averages similarity from up to five usable favorite films. The blended recommendation path, used for linked accounts and when the serving hybrid does not apply, uses content as one normalized component. Neither path uses the notebook's 70/30 quality reranker. [Model guide](models.md#content-based-retrieval-tf-idf) explains the distinction.

## Artifacts

| Artifact | Purpose |
|---|---|
| `tfidf_vectorizer.joblib` | Fitted text transformation |
| `tfidf_matrix.npz` | Sparse movie vectors |
| `title_to_idx.pkl` | Title-to-row mapping |

## Interpretation and limitations

Genre overlap is a convenient proxy, not a direct measure of user satisfaction. It rewards thematic consistency and does not measure novelty or serendipity. Duplicate titles also require a more stable identifier-based lookup in future work.

The next stage is [collaborative filtering](06_collaborative_filtering.md).

