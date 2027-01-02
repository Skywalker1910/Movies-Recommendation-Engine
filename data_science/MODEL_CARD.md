---
license: other
license_name: movielens-research-use
license_link: https://grouplens.org/datasets/movielens/latest/
tags:
- recommender-system
- movielens
---

# Movie recommendation models

Models for a non-commercial portfolio project. This repository is private and must stay private.

## Conditions of use

The models are trained on the MovieLens `ml-latest` dataset (generated 4 August 2017) from GroupLens, University of Minnesota. Its usage licence applies:

- Do not state or imply any endorsement from the University of Minnesota or GroupLens.
- Acknowledge the use of the dataset in publications.
- Do not redistribute the data without separate permission.
- No commercial or revenue-bearing use without permission from a GroupLens faculty member.

`user_item_matrix.npz` contains the ratings themselves, so publishing this repository would redistribute the dataset.

The text features (`tfidf_matrix.npz`) are built from Wikidata, which is CC0. `content_ids.npy` holds the TMDB ID of each row, used to match rows to the application's catalog. Releases before `serving-2027-01-02` built the text features from TMDB metadata.

## Files

| File | Used for |
|---|---|
| `hybrid_model.npz` | EASE + Mult-VAE + recency ranking for app users |
| `tfidf_matrix.npz`, `content_ids.npy` | Film text similarity |
| `funksvd_model.pkl`, `user_item_matrix.npz`, `user_id_map.pkl`, `movie_id_map.pkl` | Accounts linked to a MovieLens user |
| `experiments/` | Trained models that are compared in the project but not served |
| Other files in the root | Earlier releases, not served |

## Versions

Each release is one commit with a `serving-<date>` tag. The code repository records the commit in `backend/models.revision` and the checksum of every served file in `backend/models.sha256`, and the deploy refuses anything else.

Training code and measured results are in the code repository under `scripts/` and `data_science/`.

## Citation

F. Maxwell Harper and Joseph A. Konstan. 2015. The MovieLens Datasets: History and Context. ACM Transactions on Interactive Intelligent Systems 5, 4: 19:1–19:19. https://doi.org/10.1145/2827872
