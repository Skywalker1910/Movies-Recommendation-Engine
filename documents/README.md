# Documentation

The project documentation is grouped by purpose. Start with the [main README](../README.md) for the project overview.

## Data science

- [Research overview and notebook sequence](data_science/README.md): datasets, preparation, experiments, results, and limitations.
- [Model guide](data_science/models.md): model mechanics, training data, settings, evaluation protocols, and serving status.
- [Serving hybrid](data_science/10_hybrid_recommender.md): the EASE + Mult-VAE + recency ranker, its evaluation, and how it is retrained and released.
- [Historical retraining analysis](data_science/retraining_analysis.md): earlier hypotheses and the context for later artifacts.

## System architecture

- [System architecture](architecture/system_architecture.md): data flow, inference, authentication, admin, metadata, deployment, and operations.
- [Application reference](architecture/application_reference.md): configuration, API routes, and operational behavior.
- [Taste profile, badges, and quick rounds](architecture/taste_profile.md): onboarding limits, likes and ratings, the taste card, badges, in-app surveys, and the data they store.
- [Interactive GitDiagram map](https://gitdiagram.com/skywalker1910/movies-recommendation-engine): repository component view.

## Development

- [Local setup](development/local_setup.md): shared Python environment, frontend, data and models, Docker, and verification commands.
- [Refactoring report](development/refactor_report.md): frontend cleanup and test results.

## Security

- [Security review](security/security_review.md): local tests, fixes, validation limits, and remaining risks.
