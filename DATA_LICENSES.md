# Data and third-party licences

This project is non-commercial. No dataset is stored in this repository.

## MovieLens `ml-latest` (GroupLens, University of Minnesota)

The release generated on 4 August 2017: 26,024,289 ratings from 270,896 users. This copy came with Kaggle's "The Movies Dataset"; the licence label on that package does not replace GroupLens's terms, which for this release say:

- The user may not state or imply any endorsement from the University of Minnesota or the GroupLens Research Group.
- The user must acknowledge the use of the data set in publications resulting from the use of the data set.
- The user may not redistribute the data without separate permission.
- The user may not use this information for any commercial or revenue-bearing purposes without first obtaining permission from a faculty member of the GroupLens Research Project at the University of Minnesota.

How the project follows them:

- The ratings are not in git. The model repository holds a ratings matrix, so it is private, and `scripts/upload_models_hf.py` refuses to upload to a public one.
- The dataset is cited below and on the model card. No endorsement is claimed and nothing is sold.

> F. Maxwell Harper and Joseph A. Konstan. 2015. The MovieLens Datasets: History and Context. ACM Transactions on Interactive Intelligent Systems 5, 4: 19:1–19:19. https://doi.org/10.1145/2827872

## Wikidata

The film text-similarity features are built from [Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing) facts, released under CC0.

## TMDB

The film catalog, including the genres and languages used to filter and order results, originates with TMDB, and the application calls the TMDB API for details and images. The application shows the TMDB logo and this notice: "This application uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB."

The [TMDB API terms](https://www.themoviedb.org/api-terms-of-use) also limit how long its content may be cached and restrict using it in machine learning applications. Read them before reusing this project.

## IMDb non-commercial datasets

Used only in the research notebooks, for personal and non-commercial work, under [IMDb's terms](https://developer.imdb.com/non-commercial-datasets/). The application does not serve this data, and it is not redistributed.

## Versions

| What | Recorded in |
|---|---|
| Served models: release commit | `backend/models.revision` |
| Served models: file checksums | `backend/models.sha256` |
| Dataset and processed files: checksums | `data_science/datasets.sha256` (check with `sha256sum -c data_science/datasets.sha256`) |

The dataset files themselves stay on the development machine and the server.
