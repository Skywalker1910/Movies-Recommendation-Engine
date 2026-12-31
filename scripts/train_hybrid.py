"""Train and evaluate the EASE + Mult-VAE + recency hybrid.

    python scripts/train_hybrid.py                 # train, evaluate, write the model
    python scripts/train_hybrid.py --seeds 0 1 2   # also report seed-to-seed spread

Reads data_science/processed/ratings_{train,val,test}.parquet.
Writes models/hybrid_model.npz, documents/data_science/hybrid_results.json and the
landing page's copy of those results.

Evaluation: a brand-new user. Users from the val and test splits who never
appear in train give their first 5 liked films (rating >= 4); the rest of their
liked films are what a good recommender should rank highly. Half of these users
tune every setting; the other half is only used to report.

Needs PyTorch, and a GPU to finish in minutes.
"""
import argparse
import importlib.util
import json
import pathlib
import time

import numpy as np
import pandas as pd
import scipy.sparse as sp
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data_science" / "processed"

# The model is evaluated with the exact code that serves it.
_spec = importlib.util.spec_from_file_location("hybrid", ROOT / "backend" / "app" / "hybrid.py")
hybrid = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hybrid)

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
LIKED = 4.0
MIN_RATINGS_PER_FILM = 20
LIKED_SINCE = "2010-01-01"      # co-liking is learned from recent behaviour
RECENT_SINCE = "2014-01-01"     # window for the popularity signal
EASE_REGULARISATION = 500.0
EASE_NEIGHBOURS = 200           # weights kept per target film
EVAL_USERS, SEEN_AT_START, TOP_K = 4000, 5, 10
VAE_WEIGHTS, RECENT_WEIGHTS = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0), (0.1, 0.2, 0.4, 0.8, 1.6, 3.2)


def read(split):
    frame = pd.read_parquet(DATA / f"ratings_{split}.parquet",
                            columns=["userId", "movieId", "rating", "timestamp"])
    if np.issubdtype(frame.timestamp.dtype, np.number):
        frame["timestamp"] = pd.to_datetime(frame.timestamp, unit="s")
    return frame


def interaction_matrix(frame, users, items):
    return sp.csr_matrix(
        (np.ones(len(frame), np.float32),
         (frame.userId.map(users).to_numpy(), frame.movieId.map(items).to_numpy())),
        shape=(len(users), len(items)),
    )


def ease_weights(liked, lam, neighbours):
    size = liked.shape[1]
    gram = torch.zeros((size, size), device=DEVICE)
    for start in range(0, liked.shape[0], 4096):
        block = torch.as_tensor(liked[start:start + 4096].toarray(), device=DEVICE)
        gram += block.T @ block
    gram.diagonal().add_(lam)
    inverse = torch.linalg.inv(gram)
    del gram
    weights = -inverse / inverse.diagonal()[None, :]
    weights.fill_diagonal_(0)
    del inverse
    values, rows = weights.topk(neighbours, dim=0)
    pruned = torch.zeros_like(weights).scatter_(0, rows, values)
    matrix = sp.csr_matrix(pruned.cpu().numpy())
    matrix.eliminate_zeros()
    return matrix


class MultVAE(nn.Module):
    def __init__(self, items, hidden=600, latent=200):
        super().__init__()
        self.enc = nn.Linear(items, hidden)
        self.stat = nn.Linear(hidden, latent * 2)
        self.dec = nn.Linear(latent, hidden)
        self.out = nn.Linear(hidden, items)
        self.latent = latent

    def forward(self, x, drop):
        h = F.dropout(F.normalize(x, dim=1), drop, self.training)
        mean, logvar = self.stat(torch.tanh(self.enc(h))).split(self.latent, 1)
        z = mean + torch.randn_like(mean) * torch.exp(0.5 * logvar) if self.training else mean
        kl = -0.5 * (1 + logvar - mean ** 2 - logvar.exp()).sum(1).mean()
        return self.out(torch.tanh(self.dec(z))), kl

    def arrays(self):
        """Weights in the (input, output) layout hybrid.py multiplies with."""
        def numpy(tensor):
            return tensor.detach().cpu().numpy()

        return {
            "enc_w": numpy(self.enc.weight.T).astype(np.float16),
            "enc_b": numpy(self.enc.bias),
            "mu_w": numpy(self.stat.weight[:self.latent].T).astype(np.float16),
            "mu_b": numpy(self.stat.bias[:self.latent]),
            "dec_w": numpy(self.dec.weight.T).astype(np.float16),
            "dec_b": numpy(self.dec.bias),
            "out_w": numpy(self.out.weight.T).astype(np.float16),
            "out_b": numpy(self.out.bias),
        }


class NewUsers:
    """Held-out users who have shown only their first liked films."""

    def __init__(self, train_users, items):
        later = pd.concat([read("val"), read("test")])
        later = later[~later.userId.isin(train_users) & later.movieId.isin(items)]
        later = later.sort_values(["userId", "timestamp"], kind="stable")
        liked = later[later.rating >= LIKED].copy()
        liked["n"] = liked.groupby("userId").cumcount()
        counts = liked.groupby("userId").size()
        eligible = np.array(sorted(counts[counts >= 2 * SEEN_AT_START].index))
        chosen = np.random.default_rng(0).permutation(len(eligible))[:EVAL_USERS]
        users = {user: row for row, user in enumerate(eligible[chosen])}
        liked = liked[liked.userId.isin(users)]
        given = liked[liked.n < SEEN_AT_START]
        self.given = interaction_matrix(given, users, items)
        self.wanted = interaction_matrix(liked[liked.n >= SEEN_AT_START], users, items)
        cut = liked[liked.n == SEEN_AT_START - 1][["userId", "timestamp"]]
        history = later[later.userId.isin(users)].merge(
            cut.rename(columns={"timestamp": "cut"}), on="userId")
        history = history[history.timestamp <= history.cut]
        self.seen = (interaction_matrix(history, users, items) + self.given).tocsr()
        half = len(users) // 2
        self.tune, self.report = np.arange(half), np.arange(half, len(users))

    def ndcg(self, scores_for, ids):
        """NDCG@10 and hit rate per user; scores_for(ids) -> [len(ids), items]."""
        discount = 1 / torch.log2(torch.arange(2, TOP_K + 2, device=DEVICE).float())
        ideal = torch.cumsum(discount, 0)
        ndcg, hit = [], []
        for start in range(0, len(ids), 256):
            batch = ids[start:start + 256]
            scores = scores_for(batch).clone()
            seen = self.seen[batch].tocoo()
            scores[torch.as_tensor(seen.row, device=DEVICE).long(),
                   torch.as_tensor(seen.col, device=DEVICE).long()] = -1e30
            top = scores.topk(TOP_K, 1).indices
            wanted = torch.as_tensor(self.wanted[batch].toarray(), device=DEVICE)
            gain = wanted.gather(1, top)
            best = ideal[(wanted.sum(1).clamp(max=TOP_K) - 1).long()]
            ndcg += ((gain * discount).sum(1) / best).tolist()
            hit += (gain.sum(1) > 0).float().tolist()
        return np.array(ndcg), np.array(hit)


def scale(scores):
    low, high = scores.amin(1, keepdim=True), scores.amax(1, keepdim=True)
    return (scores - low) / (high - low + 1e-9)


def mean_ci(values, draws=2000):
    rng = np.random.default_rng(0)
    means = values[rng.integers(0, len(values), (draws, len(values)))].mean(1)
    return [round(float(v), 4) for v in (values.mean(), *np.percentile(means, [2.5, 97.5]))]


def train_vae(liked, users, mix_for_tuning, seed, epochs):
    torch.manual_seed(seed)
    data = liked[np.diff(liked.indptr) >= 5]
    model = MultVAE(liked.shape[1]).to(DEVICE)
    optimiser = torch.optim.Adam(model.parameters(), lr=1e-3)
    steps_per_epoch = (data.shape[0] + 499) // 500
    step, best, state = 0, -1.0, None
    for epoch in range(1, epochs + 1):
        model.train()
        order = np.random.default_rng(1000 * seed + epoch).permutation(data.shape[0])
        for start in range(0, len(order), 500):
            x = torch.as_tensor(data[order[start:start + 500]].toarray(), device=DEVICE)
            # Half the time show only a few films, as a new visitor would.
            few = torch.rand(len(x), 1, device=DEVICE) < 0.5
            count = torch.randint(3, 12, (len(x), 1), device=DEVICE).float()
            chance = torch.where(few, (count / x.sum(1, keepdim=True)).clamp(max=1),
                                 torch.ones_like(count))
            logits, kl = model(x * (torch.rand_like(x) < chance), 0.5)
            step += 1
            beta = min(0.2, 0.2 * step / (20 * steps_per_epoch))
            loss = -(F.log_softmax(logits, 1) * x).sum(1).mean() + beta * kl
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
        if epoch % 5 == 0:
            score = users.ndcg(mix_for_tuning(model), users.tune)[0].mean()
            print(f"  seed {seed} epoch {epoch}: tuning NDCG {score:.4f}", flush=True)
            if score > best:
                best, best_epoch = score, epoch
                state = {k: v.clone() for k, v in model.state_dict().items()}
    model.load_state_dict(state)
    model.eval()
    return model, best_epoch


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--seeds", type=int, nargs="+", default=[0],
                        help="the first seed's model is written")
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--out", type=pathlib.Path, default=ROOT / "models" / "hybrid_model.npz")
    parser.add_argument("--report", type=pathlib.Path,
                        default=ROOT / "documents" / "data_science" / "hybrid_results.json")
    args = parser.parse_args()
    started = time.time()

    train = read("train")
    counts = train.movieId.value_counts()
    movie_ids = np.sort(counts[counts >= MIN_RATINGS_PER_FILM].index.to_numpy())
    items = {movie: row for row, movie in enumerate(movie_ids)}
    train_users = pd.Index(train.userId.unique())
    users_index = {user: row for row, user in enumerate(train_users)}
    known = train[train.movieId.isin(items)]

    recent_liked = known[(known.timestamp >= LIKED_SINCE) & (known.rating >= LIKED)]
    liked = interaction_matrix(recent_liked, users_index, items)
    recent_counts = np.bincount(
        known[known.timestamp >= RECENT_SINCE].movieId.map(items).to_numpy(),
        minlength=len(items))
    recent = np.log1p(recent_counts).astype(np.float32)
    users = NewUsers(train_users, items)
    print(f"{len(items):,} films, {liked.nnz:,} recent likes, "
          f"{users.given.shape[0]:,} new users to evaluate", flush=True)

    ease = ease_weights(liked, EASE_REGULARISATION, EASE_NEIGHBOURS)
    ease_dense = torch.as_tensor(ease.toarray(), device=DEVICE)
    recency = torch.as_tensor(recent / recent.max(), device=DEVICE)

    def given(ids):
        return torch.as_tensor(users.given[ids].toarray(), device=DEVICE)

    def ease_scores(ids):
        return scale(given(ids) @ ease_dense)

    def vae_scores(model):
        def scores(ids):
            model.eval()
            with torch.no_grad():
                return scale(model(given(ids), 0.0)[0])
        return scores

    def mix(model, w_vae, w_recent):
        network = vae_scores(model) if w_vae else None

        def scores(ids):
            total = ease_scores(ids) + w_recent * recency
            return total + w_vae * network(ids) if w_vae else total
        return scores

    def tuned(candidates):
        return max(candidates, key=lambda c: users.ndcg(mix(*c), users.tune)[0].mean())

    popular_all = torch.as_tensor(
        np.bincount(known.movieId.map(items).to_numpy(), minlength=len(items)).astype(np.float32),
        device=DEVICE)
    popular_recent = torch.as_tensor(recent_counts.astype(np.float32), device=DEVICE)
    ease_only = tuned([(None, 0, w) for w in RECENT_WEIGHTS])
    baselines = {
        "popular, all time": lambda ids: popular_all.expand(len(ids), -1),
        f"popular since {RECENT_SINCE[:4]}": lambda ids: popular_recent.expand(len(ids), -1),
        "EASE + recency": mix(*ease_only),
    }
    results = {"protocol": "new user, 5 liked films, tuned on one half, reported on the other",
               "reportUsers": int(len(users.report)), "models": {}}
    per_user = {}
    for name, scores_for in baselines.items():
        ndcg, hit = users.ndcg(scores_for, users.report)
        per_user[name] = ndcg
        results["models"][name] = {"ndcg@10": mean_ci(ndcg), "hit@10": round(float(hit.mean()), 4)}

    seed_scores, exported = [], None
    for seed in args.seeds:
        model, epoch = train_vae(
            liked, users, lambda m: mix(m, 1.0, ease_only[2]), seed, args.epochs)
        _, w_vae, w_recent = tuned(
            [(model, v, r) for v in VAE_WEIGHTS for r in RECENT_WEIGHTS])
        ndcg, hit = users.ndcg(mix(model, w_vae, w_recent), users.report)
        seed_scores.append(float(ndcg.mean()))
        if exported is None:
            exported = (model, w_vae, w_recent, epoch, ndcg, hit)

    model, w_vae, w_recent, epoch, ndcg, hit = exported
    name = "EASE + Mult-VAE + recency"
    results["models"][name] = {
        "ndcg@10": mean_ci(ndcg), "hit@10": round(float(hit.mean()), 4),
        "ndcg@10 minus EASE + recency": mean_ci(ndcg - per_user["EASE + recency"]),
        "weights": {"multVae": w_vae, "recency": w_recent}, "epoch": epoch,
        "ndcg@10 by seed": [round(s, 4) for s in seed_scores],
    }

    meta = {"format": hybrid.FORMAT_VERSION, "films": len(items), "seed": args.seeds[0],
            "likedSince": LIKED_SINCE, "recentSince": RECENT_SINCE,
            "easeRegularisation": EASE_REGULARISATION, "easeNeighbours": EASE_NEIGHBOURS,
            "epochs": epoch, "ndcg@10": results["models"][name]["ndcg@10"][0]}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        args.out, meta=np.array(json.dumps(meta)), movie_ids=movie_ids.astype(np.int32),
        ease_data=ease.data.astype(np.float32), ease_indices=ease.indices.astype(np.int32),
        ease_indptr=ease.indptr.astype(np.int32), recent=recent,
        weights=np.array([w_vae, w_recent], np.float32), **model.arrays())

    # Score the report users again through the serving code, from the saved file.
    served = hybrid.HybridModel.load(args.out)
    served_scores = []
    for row in users.report:
        total, _ = served.score(users.given[row].indices.astype(np.int64))
        total[users.seen[row].indices] = -np.inf
        top = np.argsort(-total)[:TOP_K]
        wanted = users.wanted[row]
        gains = np.isin(top, wanted.indices)
        discount = 1 / np.log2(np.arange(2, TOP_K + 2))
        served_scores.append((gains * discount).sum() / discount[:min(wanted.nnz, TOP_K)].sum())
    results["models"][name]["ndcg@10 through serving code"] = round(float(np.mean(served_scores)), 4)
    results["modelFile"] = {"bytes": args.out.stat().st_size}
    args.report.write_text(json.dumps(results, indent=2) + "\n")
    # The landing page reads its scores from this copy.
    page = ROOT / "frontend" / "src" / "content" / "modelResults.json"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))
    print(f"done in {time.time() - started:.0f}s")


if __name__ == "__main__":
    main()
