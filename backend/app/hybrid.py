"""Hybrid ranker for anyone who has liked at least one film.

    score = EASE + w_vae * Mult-VAE + w_recent * recent popularity

EASE is a linear model of which films are liked together. Mult-VAE is a small
neural autoencoder. Both start from a list of liked films rather than a user ID,
so they work for someone who signed up a minute ago. Each part is scaled to
0..1 before adding.

Only NumPy and SciPy are used here: PyTorch is needed to train the network
(scripts/train_hybrid.py) but not to run it.
"""
from __future__ import annotations

import json

import numpy as np
import scipy.sparse as sp

FORMAT_VERSION = 1


def _scale(values: np.ndarray) -> np.ndarray:
    low, high = float(values.min()), float(values.max())
    return (values - low) / (high - low + 1e-9)


class HybridModel:
    def __init__(self, arrays):
        meta = json.loads(str(arrays["meta"]))
        if meta.get("format") != FORMAT_VERSION:
            raise ValueError(f"Unsupported hybrid model format: {meta.get('format')}")
        self.meta = meta
        self.movie_ids = np.asarray(arrays["movie_ids"], dtype=np.int64)
        self.row_of = {int(movie): row for row, movie in enumerate(self.movie_ids)}
        size = len(self.movie_ids)
        # weights[source, target]: how much liking `source` speaks for `target`
        self.ease = sp.csr_matrix(
            (arrays["ease_data"], arrays["ease_indices"], arrays["ease_indptr"]),
            shape=(size, size),
        )
        self.net = {
            name: np.asarray(arrays[name], dtype=np.float32)
            for name in ("enc_w", "enc_b", "mu_w", "mu_b", "dec_w", "dec_b", "out_w", "out_b")
        }
        self.recent = _scale(np.asarray(arrays["recent"], dtype=np.float32))
        self.vae_weight, self.recent_weight = (float(w) for w in arrays["weights"])

    @classmethod
    def load(cls, path) -> "HybridModel":
        # allow_pickle=False: loading the file can never run code.
        with np.load(path, allow_pickle=False) as arrays:
            return cls(arrays)

    def rows_for(self, movie_ids) -> np.ndarray:
        """Model rows for the MovieLens IDs it knows, without repeats."""
        rows = {self.row_of[m] for m in movie_ids if m in self.row_of}
        return np.array(sorted(rows), dtype=np.int64)

    def _ease(self, liked: np.ndarray) -> np.ndarray:
        return np.asarray(self.ease[liked].sum(axis=0), dtype=np.float32).ravel()

    def _vae(self, liked: np.ndarray) -> np.ndarray:
        n = self.net
        # The input is a unit-length 0/1 vector, so only the liked rows matter.
        first = n["enc_w"][liked].sum(axis=0) / np.sqrt(len(liked)) + n["enc_b"]
        latent = np.tanh(first) @ n["mu_w"] + n["mu_b"]
        hidden = np.tanh(latent @ n["dec_w"] + n["dec_b"])
        return hidden @ n["out_w"] + n["out_b"]

    def score(self, liked: np.ndarray):
        """Return (total, parts) over every film in the model, for liked rows."""
        if len(liked) == 0:
            raise ValueError("At least one liked film is needed")
        parts = {
            "ease": _scale(self._ease(liked)),
            "multVae": self.vae_weight * _scale(self._vae(liked)),
            "recency": self.recent_weight * self.recent,
        }
        return parts["ease"] + parts["multVae"] + parts["recency"], parts

    def because_of(self, liked: np.ndarray, target: int):
        """The liked film that speaks most for `target`, or None."""
        weights = self.ease[liked][:, target].toarray().ravel()
        best = int(weights.argmax())
        return int(liked[best]) if weights[best] > 0 else None
