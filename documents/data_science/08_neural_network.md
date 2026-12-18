# Notebook 08: Neural Collaborative Filtering

Notebook: `data_science/notebooks/08_neural_network.ipynb`

## Objective

Evaluate whether a NeuMF architecture improves rating prediction by learning nonlinear interactions between user and movie embeddings.

## Notebook v1 architecture

NeuMF combines two branches:

- generalized matrix factorization with 32-dimensional embeddings;
- a multilayer perceptron with 64-dimensional embeddings and hidden layers of 128, 64, and 32 units.

The concatenated representation passes through a linear output and a scaled sigmoid that restricts predictions to the 0.5 to 5.0 rating range.

| Parameter | Value |
|---|---:|
| Users | 244,905 |
| Movies | 28,733 |
| Approximate parameters | 26.3 million |
| Dropout | 0.2 |
| Optimizer | Adam |
| Learning rate | 0.0005 |
| Adam weight decay | 0.0001 |
| Batch size | 4,096 |
| Epochs | 10 |
| Learning-rate scheduler | Halve after three non-improving validation epochs |

## Training

The notebook experiment used all 20,720,316 training ratings on a CUDA-capable GPU. A 500,000-row validation sample was evaluated after each epoch. An earlier 2-million-row training sample overfit because most user embeddings received too few observations. The notebook also describes reducing the learning rate from an earlier 0.001 and increasing regularization, but does not record a controlled tuning grid.

The best sampled validation RMSE was **0.9996 at epoch 3**, and that checkpoint was restored. On the separate 200 qualifying-user protocol shared with Notebooks 06 and 07, the result was:

| Model | RMSE | MAE |
|---|---:|---:|
| NeuMF | 1.0725 | 0.8078 |
| FunkSVD reference | 0.7600 | 0.5627 |

NeuMF did not outperform the simpler factorization model for established users. The 200-user result covers 14,956 predictions. It is useful negative evidence: additional model complexity did not compensate for the sparse, high-cardinality embedding problem under this training design.

## Artifacts

| Artifact | Purpose |
|---|---|
| `ncf_model_weights.pt` | PyTorch state dictionary |
| `ncf_config.pkl` | Architecture parameters |
| `ncf_user_enc.pkl` | User index mapping |
| `ncf_movie_enc.pkl` | Movie index mapping |
| `ncf_user_embeddings.npy` | Exported user embeddings |
| `ncf_item_embeddings.npy` | Exported movie embeddings |
| `ncf_eval_metrics.pkl` | Qualifying-user metrics |
| `ncf_training_curve.png` | Epoch-level training record |

## Later retraining and serving status

The repository contains later retraining scripts and metrics in addition to this notebook's v1 result:

| Version | Architecture and regularization | Trained epochs | Recorded RMSE / MAE | Location |
|---|---|---:|---:|---|
| Notebook v1 | GMF 32; MLP 64, layers 128/64/32; dropout 0.2; weight decay 0.0001 | 10 | 1.0725 / 0.8078 | Notebook record |
| Retrained v2 | GMF 16; MLP 32, layers 64/32; dropout 0.4; weight decay 0.005 | 25 | 0.8543 / 0.6452 | Root `models/` |
| Staged v3 | GMF 24; MLP 48, layers 96/48; dropout 0.3; weight decay 0.001 | 40 | 0.7992 / 0.6021 | `models/v3/` |

Both later scripts use batch size 2,048 and learning rate 0.0005; their metric/config files record the shown results. They sample qualifying validation users independently from the notebook, so the figures are not a controlled paired comparison. The Flask service reads root `models/` by default, which locally contains v2. It does not load staged v3 without artifact promotion. A local artifact-load check succeeded for the root checkpoint. NeuMF scores apply only to users and movies represented in its training mappings; the backend continues with other signals if the checkpoint is unavailable. [Model guide](models.md#neural-collaborative-filtering-neumf) gives the full version context.

## Limitations

- Validation during training used a sample rather than the full validation partition.
- The power-user evaluation does not establish behavior for cold-start users.
- Only one architecture family and a small hyperparameter set were studied.
- New application accounts and movies outside the training mappings cannot receive NeuMF scores.

The next stage is the [hybrid model](09_hybrid_model.md).

