"""Exact collaborative filtering scores and Torch item embedding objectives."""

from collections import defaultdict

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .common import masked_mean
from .retrieval import negative_ids


class CollaborativeFilter(nn.Module):
    def __init__(self, kind, cfg):
        super().__init__()
        self.kind = kind
        self.neighbor_count = cfg.get("k_neighbors", 20)
        self.min_similarity = cfg.get("min_similarity", 0.1)
        self.alpha = cfg.get("alpha", 1.0)
        self.register_buffer("users", torch.empty(0, dtype=torch.long))
        self.register_buffer("items", torch.empty(0, dtype=torch.long))
        self.register_buffer("interactions", torch.empty(0, 0))
        self.register_buffer("neighbors", torch.empty(0, 0, dtype=torch.long))
        self.register_buffer("weights", torch.empty(0, 0))

    @torch.no_grad()
    def fit(self, user, item, label):
        positive = label.reshape(-1).eq(1)
        device = self.users.device
        self.users, u = torch.unique(
            user[positive].to(device), sorted=True, return_inverse=True
        )
        self.items, i = torch.unique(
            item[positive].to(device), sorted=True, return_inverse=True
        )
        if not u.numel():
            raise ValueError(
                "Collaborative filtering requires positive training interactions"
            )
        self.interactions = torch.zeros(len(self.users), len(self.items), device=device)
        self.interactions[u, i] = 1.0
        if self.kind == "swing":
            similarity = self._swing()
            self.weights, self.neighbors = self._top_neighbors(similarity, 0)
        else:
            axis = self.interactions if self.kind == "user_cf" else self.interactions.T
            axis = F.normalize(axis, dim=1)
            results = [
                self._top_neighbors(values @ axis.T, start)
                for start in range(0, len(axis), 256)
                for values in [axis[start : start + 256]]
            ]
            self.weights, self.neighbors = map(torch.cat, zip(*results))
        return self

    def _top_neighbors(self, similarity, start):
        rows = torch.arange(len(similarity), device=similarity.device)
        similarity[rows, rows + start] = 0.0
        similarity.masked_fill_(similarity < self.min_similarity, 0.0)
        return similarity.topk(min(self.neighbor_count, similarity.shape[1]), dim=1)

    def _swing(self):
        x = self.interactions
        user_weight = x.sum(1).clamp_min(1).rsqrt()
        overlap = x @ x.T
        result = x.new_zeros((len(self.items), len(self.items)))
        for u, v in torch.triu(overlap >= 2, diagonal=1).nonzero().tolist():
            items = (x[u] * x[v]).nonzero().flatten()
            weight = 2 * user_weight[u] * user_weight[v] / (self.alpha + overlap[u, v])
            result[items[:, None], items[None, :]] += weight
        return result

    def recommend(self, user, count):
        index = torch.searchsorted(self.users, user)
        if index == len(self.users) or self.users[index] != user:
            return self.items[:0]
        seen = self.interactions[index].bool()
        if self.kind == "user_cf":
            scores = self.weights[index] @ self.interactions[self.neighbors[index]]
        else:
            scores = self.interactions.new_zeros(len(self.items))
            scores.scatter_add_(
                0, self.neighbors[seen].flatten(), self.weights[seen].flatten()
            )
        scores.masked_fill_(seen, 0.0)
        values, items = scores.topk(min(count, len(scores)))
        return self.items[items[values > 0]]


class ItemEmbedding(nn.Module):
    """Item2Vec skip-gram or EGES feature-weighted graph skip-gram."""

    def __init__(self, kind, vocabulary, cfg, genres=None):
        super().__init__()
        self.kind = kind
        self.item_count = vocabulary
        width = cfg.get("EmbDim", cfg.get("emb_dim", 16))
        self.item = nn.Embedding(vocabulary, width, padding_idx=0)
        self.context = nn.Embedding(vocabulary, width, padding_idx=0)
        self.negative_count = cfg.get("negative", 5)
        if kind == "eges":
            self.genre = nn.Embedding(int(genres.max()) + 1, width)
            self.attention = nn.Embedding(vocabulary, 2)
            nn.init.zeros_(self.attention.weight)
            self.register_buffer("genres", genres.long())

    def vectors(self, items):
        ids = self.item(items)
        if self.kind == "item2vec":
            return ids
        genres = self.genre(self.genres[items])
        weights = self.attention(items).softmax(-1)
        return (torch.stack((ids, genres), -2) * weights[..., None]).sum(-2)

    def loss(self, centers, context):
        center = self.vectors(centers)
        neg = negative_ids(context, self.negative_count, self.item_count)
        positive = (center * self.context(context)).sum(-1)
        negative = torch.einsum("bd,bnd->bn", center, self.context(neg))
        return (F.softplus(-positive) + F.softplus(negative).sum(-1)).mean()

    def catalog_scores(self, history):
        user = masked_mean(self.vectors(history), history.ne(0))
        catalog = self.vectors(torch.arange(self.item_count, device=history.device))
        return F.normalize(user, dim=-1) @ F.normalize(catalog, dim=-1).T


def embedding_pairs(histories, kind, rng, cfg, options, maximum=None):
    # Build non-padding sequences, avoiding repeated identical histories.
    sequences = {tuple(row[row != 0].tolist()) for row in histories}
    sequences = sorted(sequence for sequence in sequences if len(sequence) >= 2)
    window = cfg.get("Window", options.get("window_size", 5))
    if kind == "eges":
        graph = defaultdict(set)
        for path in sequences:
            for left, right in zip(path, path[1:]):
                graph[left].add(right)
                graph[right].add(left)
        adjacency = {key: sorted(neighbors) for key, neighbors in graph.items()}

        def walks():
            for _ in range(options.get("num_walks", 10)):
                for source in rng.permutation(sorted(adjacency)):
                    walk = [source]
                    for _ in range(options.get("walk_length", 10) - 1):
                        walk.append(rng.choice(adjacency[walk[-1]]))
                    yield walk

        sequences = walks()
    else:
        threshold = cfg.get("MinCount", 1)
        counts = np.bincount(histories.reshape(-1))
        sequences = (
            [item for item in path if counts[item] >= threshold] for path in sequences
        )
    pairs = []
    for path in sequences:
        for i, center in enumerate(path):
            for j in range(max(0, i - window), min(len(path), i + window + 1)):
                if i != j:
                    pairs.append((center, path[j]))
                    if maximum and len(pairs) >= maximum:
                        return torch.tensor(pairs, dtype=torch.long)
    if not pairs:
        raise ValueError(f"No context pairs for {kind}")
    return torch.tensor(pairs, dtype=torch.long)
