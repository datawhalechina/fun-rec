"""Use the repository's original datasets and configurations with PyTorch."""

import os
import pickle
import random
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch
from sklearn.metrics import roc_auc_score
from torch.nn import functional as F
from torch.utils.data import DataLoader, TensorDataset

from funrec_core.config import load_config
from funrec_core.data.config import build_dataset_config
from funrec_core.data.data_utils import read_pkl_data
from funrec_core.data.loaders import load_data
from funrec_core.data.paths import load_env_with_fallback
from funrec_core.features.feature_column import FeatureColumn
from funrec_core.features.processors import prepare_features
from funrec_core.ranking_metrics import group_auc

from . import CLASSICAL, EMBEDDING, HISTORY, RANKING, RERANK, SEQUENTIAL, build_model
from .classical import embedding_pairs
from .fixtures import classical_fixture, embedding_fixture, schema_fixture


def _clip(samples, count):
    return (
        {name: value[:count] for name, value in samples.items()} if count else samples
    )


def _batches(features, labels, batch_size, device, shuffle=False):
    names = tuple(features)
    target_names = tuple(labels)
    arrays = [features[f] for f in names] + [labels[k] for k in target_names]
    tensors = TensorDataset(*[torch.as_tensor(array) for array in arrays])
    for batch in DataLoader(tensors, batch_size=batch_size, shuffle=shuffle):
        x = {name: value.to(device) for name, value in zip(names, batch)}
        y = {
            name: value.to(device)
            for name, value in zip(target_names, batch[len(names) :])
        }
        yield x, y


def _rank_logits(model, x, labels):
    output = model(x)
    if isinstance(output, tuple):
        output, aux = output
    else:
        aux = 0.0
    if not isinstance(output, dict):
        output = {next(iter(labels)): output}
    return output, aux


def _ranking_loss(model, x, labels, config):
    logits, auxiliary = _rank_logits(model, x, labels)
    losses = []
    weights = config.training.get("loss_weights", [1.0] * len(labels))
    for weight, (task, score) in zip(weights, logits.items()):
        target = labels[task].reshape_as(score).float()
        valid = torch.isfinite(target) & (target >= 0)
        loss = F.binary_cross_entropy_with_logits(
            score[valid], target[valid], reduction="sum"
        )
        losses.append(weight * loss / valid.sum().clamp_min(1))
    return sum(losses) + auxiliary


def _catalog(columns, train, test, device):
    item = next(field for field in columns if field.name == "movie_id")
    catalog = {"movie_id": torch.arange(item.vocab_size, device=device)}
    for col in columns:
        if col.name != "movie_id" and {"item", "target_item"}.intersection(col.group):
            table = np.zeros(item.vocab_size, dtype=np.int64)
            for part in (test, train):
                table[np.asarray(part["movie_id"])] = np.asarray(part[col.name])
            catalog[col.name] = torch.as_tensor(table, device=device)
    return catalog


def _scores_at_k(ranked, targets, ks):
    hit = ranked.eq(targets[:, None])
    metrics = {}
    for k in ks:
        selected = hit[:, :k]
        metrics[f"hit_rate@{k}"] = float(selected.any(1).float().mean())
        metrics[f"precision@{k}"] = float(selected.sum(1).float().mean() / k)
        discount = (
            torch.arange(2, selected.size(1) + 2, device=ranked.device).float().log2()
        )
        metrics[f"ndcg@{k}"] = float((selected / discount).sum(1).mean())
    return metrics


@torch.no_grad()
def _catalog_metrics(model, x_test, targets, catalogue, ks, batch_size, device, mode):
    predictions, expected = [], []
    for x, y in _batches(x_test, {"target": targets}, batch_size, device):
        target = y["target"].reshape(-1).long()
        score = (
            model.catalog_scores(x["history"])
            if mode == "embedding"
            else model.catalog_scores(x, catalogue)
        )
        score[:, 0] = -torch.inf
        history = next(
            (x[key] for key in ("history", "seq_ids", "hist_movie_id") if key in x),
            None,
        )
        if history is not None:
            # Repeated target events are valid targets even if the item is in history.
            seen = history.masked_fill(history.eq(target[:, None]), 0)
            score.scatter_(1, seen, -torch.inf)
        predictions.append(
            score.topk(min(max(ks), score.shape[1]), dim=1).indices.cpu()
        )
        expected.append(target.cpu())
    return _scores_at_k(torch.cat(predictions), torch.cat(expected), ks)


@torch.no_grad()
def _ranking_metrics(model, test, labels, batch_size, device):
    predictions = {task: [] for task in labels}
    for x, y in _batches(test, labels, batch_size, device):
        outputs, _ = _rank_logits(model, x, y)
        for task, values in outputs.items():
            predictions[task].append(values.sigmoid().cpu().numpy())
    metrics = {}
    user = test.get("user_id", np.arange(len(next(iter(labels.values()))))).reshape(-1)
    for task, target in labels.items():
        target = target.reshape(-1)
        probs = np.concatenate(predictions[task]).reshape(-1)
        valid = np.isfinite(target) & (target >= 0)
        if len(np.unique(target[valid])) < 2:
            raise ValueError(f"{task} requires both classes in test data")
        auc = roc_auc_score(target[valid], probs[valid])
        gauc, users = group_auc({"user_id": user[valid]}, target[valid], probs[valid])
        suffix = f"_{task}" if len(labels) > 1 else ""
        metrics.update(
            {
                f"auc{suffix}": float(auc),
                f"gauc{suffix}": float(gauc),
                f"val_user{suffix}": users,
            }
        )
    return metrics


@torch.no_grad()
def _rerank_metrics(model, test, labels, cfg, batch_size, device):
    sorted_labels, original_labels = [], []
    for x, y in _batches(test, labels, min(batch_size, 32), device):
        target = y["label"].float().clamp_min(0)
        sorted_labels.append(target.gather(1, model.order(x, cfg)).cpu())
        original_labels.append(target.cpu())
    actual, original = torch.cat(sorted_labels), torch.cat(original_labels)
    ideal = original.sort(descending=True).values
    metrics = {}
    for k in cfg.get("k_list", [5, 10]):
        n = min(k, actual.shape[1])
        discount = torch.arange(2, n + 2).float().log2()
        dcg = ((2 ** actual[:, :n] - 1) / discount).sum(1)
        best = ((2 ** ideal[:, :n] - 1) / discount).sum(1)
        metrics[f"ndcg@{k}"] = float((dcg / best.clamp_min(1e-8)).mean())
        for prefix, ordered in (("old", original), ("new", actual)):
            relevant = ordered[:, :n].gt(0).float()
            precision = relevant.cumsum(1) / torch.arange(1, n + 1)
            average_precision = (relevant * precision).sum(1) / relevant.sum(
                1
            ).clamp_min(1)
            metrics[f"{prefix}_p@{k}"] = float(relevant.mean())
            metrics[f"{prefix}_map@{k}"] = float(average_precision.mean())
        metrics[f"precision@{k}"] = metrics[f"p@{k}"] = metrics[f"new_p@{k}"]
        metrics[f"map@{k}"] = metrics[f"new_map@{k}"]
    return metrics


def _run_classical(name, cfg, train, test, device, limit):
    model = build_model(name, (), cfg.training["model_params"], ()).to(device)
    model.fit(
        *[torch.as_tensor(x[:limit]) for x in (*train["features"], train["labels"])]
    )
    user, item = test["features"]
    labeled = {}
    for uid, movie in zip(user[:limit], item[:limit]):
        labeled.setdefault(int(uid), set()).add(int(movie))
    ks = cfg.evaluation.get("k_list", [5, 10])
    scores = {f"{metric}@{k}": 0.0 for metric in ("precision", "hit_rate") for k in ks}
    for uid, truth in labeled.items():
        top = model.recommend(torch.tensor(uid, device=device), max(ks)).tolist()
        for k in ks:
            count = len(set(top[:k]) & truth)
            scores[f"precision@{k}"] += count / k
            scores[f"hit_rate@{k}"] += bool(count)
    return model, {key: value / len(labeled) for key, value in scores.items()}, {}


def _run_embedding(
    name, cfg, train, test, vocab, epochs, batch_size, device, seed, limit
):
    history_name = "hist_movie_id" if "hist_movie_id" in train else "hist_movie_id_list"
    train, test = _clip(train, limit), _clip(test, limit)
    hist = np.asarray(train[history_name])
    values = vocab.get("movie_id", vocab.get("movieId"))
    vocabulary = max(values.values()) + 1 if isinstance(values, dict) else int(values)
    genres = None
    if name == "eges":
        genres = torch.zeros(vocabulary, dtype=torch.long)
        genres[torch.as_tensor(train["movie_id"]).long()] = torch.as_tensor(
            train["genres"]
        ).long()
    params = cfg.training["model_params"]
    options = (cfg.training.get("data_preprocessing") or [{}])[0]
    pairs = embedding_pairs(
        hist,
        name,
        np.random.default_rng(seed),
        params,
        options,
        maximum=limit * 40 if limit else None,
    )
    model = build_model(name, (), params, (), vocabulary, genres).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.003)
    maximum_epochs = epochs or cfg.training.get("epochs", 1)
    for _ in range(maximum_epochs):
        for batch in DataLoader(pairs, batch_size=max(batch_size, 256), shuffle=True):
            center, context = batch.to(device).T
            optimizer.zero_grad(set_to_none=True)
            model.loss(center, context).backward()
            optimizer.step()
    model.eval()
    metrics = _catalog_metrics(
        model,
        {"history": test[history_name]},
        test["movie_id"],
        None,
        cfg.evaluation.get("k_list", [5, 10]),
        batch_size,
        device,
        "embedding",
    )
    extra = {"item_count": vocabulary, "genres": genres}
    return model, metrics, extra


def _raw(name, cfg, fixture, *, raw_data_path, datasets):
    if not fixture:
        train, test = load_data(cfg.data, raw_data_path=raw_data_path, datasets=datasets)
        if name in EMBEDDING:
            return (
                train,
                test,
                read_pkl_data(datasets[cfg.data["dataset_name"]]["dict_path"]),
            )
        return train, test, None
    if name in CLASSICAL:
        train, test = classical_fixture()
        return train, test, None
    if name in EMBEDDING:
        return embedding_fixture()
    return schema_fixture(cfg)


def _prepare(cfg, train, test, fixture_vocabulary, dataset_config):
    if fixture_vocabulary is None:
        return prepare_features(cfg.features, train, test, dataset_config, verbose=False)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "features.pkl"
        path.write_bytes(pickle.dumps(fixture_vocabulary))
        return prepare_features(
            cfg.features, train, test, {"dict_path": path}, verbose=False
        )


def run_legacy(
    name,
    *,
    batch_size,
    epochs,
    seed,
    device,
    fixture=False,
    limit=None,
    raw_data_path=None,
    processed_data_path=None,
):
    random.seed(seed)
    torch.manual_seed(seed)
    np.random.seed(seed)
    cfg = load_config(name)
    datasets = {}
    if not fixture:
        if raw_data_path is None or processed_data_path is None:
            load_env_with_fallback()
            if raw_data_path is None:
                raw_data_path = os.environ["FUNREC_RAW_DATA_PATH"]
            if processed_data_path is None:
                processed_data_path = os.environ["FUNREC_PROCESSED_DATA_PATH"]
        datasets = build_dataset_config(processed_data_path)
    train, test, vocabulary = _raw(
        name, cfg, fixture, raw_data_path=raw_data_path, datasets=datasets
    )
    params = cfg.training["model_params"]
    descriptor = {"name": name, "params": params, "fields": [], "tasks": []}
    if name in CLASSICAL:
        model, metrics, extra = _run_classical(name, cfg, train, test, device, limit)
        return model, metrics, {**descriptor, **extra}
    if name in EMBEDDING:
        model, metrics, extra = _run_embedding(
            name, cfg, train, test, vocabulary, epochs, batch_size, device, seed, limit
        )
        return model, metrics, {**descriptor, **extra}

    train = _clip(train, limit or cfg.training.get("subsample_size"))
    test = _clip(test, limit)
    columns, prepared = _prepare(
        cfg, train, test, vocabulary, datasets.get(cfg.features.get("dataset_name"))
    )
    x_train = prepared["train"]["features"]
    x_test = prepared["test"]["features"]
    tasks = list(cfg.features.get("task_names", ()))
    # Preserve task-name mapping even if raw columns appear in a different order.
    y_train = {key: train[key] for key in tasks if key in train}
    y_test = {key: test[key] for key in tasks if key in test}
    default_lr = cfg.training.get("learning_rate", 0.001)
    model = build_model(name, columns, params, tasks).to(device)
    descriptor.update(
        fields=[{**asdict(c), "vocab_size": int(c.vocab_size)} for c in columns],
        tasks=tasks,
    )
    optimizer = torch.optim.Adam(model.parameters(), lr=default_lr)
    catalog = (
        _catalog(columns, x_train, x_test, device)
        if name not in RANKING | RERANK | SEQUENTIAL
        else None
    )
    for _ in range(epochs or cfg.training.get("epochs", 1)):
        for x, y in _batches(x_train, y_train, batch_size, device, shuffle=True):
            optimizer.zero_grad(set_to_none=True)
            if name in HISTORY | SEQUENTIAL:
                loss = model.loss(x, catalog)
            elif name in RERANK:
                weights = cfg.training.get("loss_weights", [1.0, 0.5])
                loss = model.loss(x, y["label"].float(), weights[1])
            else:
                loss = _ranking_loss(model, x, y, cfg)
            if not torch.isfinite(loss):
                raise ValueError(f"Non-finite training loss for {name}")
            loss.backward()
            optimizer.step()

    model.eval()
    if name in RANKING:
        metrics = _ranking_metrics(model, x_test, y_test, batch_size, device)
    elif name in RERANK:
        metrics = _rerank_metrics(
            model, x_test, y_test, cfg.evaluation, batch_size, device
        )
    else:
        target = test["label_list"] if name in SEQUENTIAL else test["movie_id"]
        metrics = _catalog_metrics(
            model,
            x_test,
            target,
            catalog,
            cfg.evaluation.get("k_list", [5, 10]),
            batch_size,
            device,
            "catalog",
        )
    return model, metrics, descriptor


def restore_legacy(checkpoint, device):
    spec = checkpoint["descriptor"]
    model = build_model(
        spec["name"],
        [FeatureColumn(**cols) for cols in spec["fields"]],
        spec["params"],
        spec["tasks"],
        spec.get("item_count"),
        spec.get("genres"),
    )
    state = checkpoint["state_dict"]
    if spec["name"] in CLASSICAL:
        for key, value in state.items():
            getattr(model, key).resize_(value.shape)
    model.load_state_dict(state)
    return model.to(device).eval()
