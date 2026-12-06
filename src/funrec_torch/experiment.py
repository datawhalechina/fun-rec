"""Train and evaluate the FunRec PyTorch model registry."""

import argparse
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd
import torch
from dotenv import load_dotenv
from sklearn.metrics import roc_auc_score
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from funrec_core.ranking_metrics import group_auc
from funrec_core.unified_ranking import (
    CONTEXT_FIELDS,
    UNIFIED_RANKING_MODELS,
    build_samples,
)

from .legacy import LEGACY_MODELS
from .models import UnifiedRanker

FEATURES = (*CONTEXT_FIELDS, "history_items", "history_actions")


def _loader(samples, batch_size, shuffle=False, generator=None):
    features = [torch.from_numpy(samples[name]).long() for name in FEATURES]
    labels = torch.from_numpy(samples["label"])
    return DataLoader(
        TensorDataset(*features, labels),
        batch_size=batch_size,
        shuffle=shuffle,
        generator=generator,
    )


def _batch_to_device(batch, device):
    x = {key: values.to(device) for key, values in zip(FEATURES, batch[:-1])}
    return x, batch[-1].to(device)


def run_experiment(
    architecture,
    train,
    test,
    vocabulary,
    *,
    batch_size=256,
    epochs=1,
    seed=42,
    device="cpu",
):
    """Return the trained ranker and the same AUC/gAUC metrics as the Keras runner."""
    if batch_size < 1 or epochs < 1:
        raise ValueError("Batch size and epochs must be positive")
    torch.manual_seed(seed)
    model = UnifiedRanker(architecture, vocabulary).to(device)
    objective = nn.BCEWithLogitsLoss()
    optimizer = torch.optim.Adam(model.parameters(), eps=1e-7)
    train_batches = _loader(
        train, batch_size, shuffle=True, generator=torch.Generator().manual_seed(seed)
    )
    model.train()
    for _ in range(epochs):
        for batch in train_batches:
            features, labels = _batch_to_device(batch, device)
            optimizer.zero_grad(set_to_none=True)
            loss = objective(model(features), labels)
            loss.backward()
            optimizer.step()

    model.eval()
    with torch.inference_mode():
        scores = np.concatenate(
            [
                model(_batch_to_device(batch, device)[0]).sigmoid().cpu().numpy()
                for batch in _loader(test, batch_size)
            ]
        )
    gauc, users = group_auc({"user_id": test["eval_user_id"]}, test["label"], scores)
    return model, {
        "auc": float(roc_auc_score(test["label"], scores)),
        "gauc": float(gauc),
        "val_user": users,
    }


def save_checkpoint(path, model, architecture, vocabulary=None, descriptor=None):
    """Save encoded input vocabulary sizes and weights for local inference."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            payload = {
                "architecture": architecture,
                "vocabulary": vocabulary,
                "state_dict": model.state_dict(),
            }
            if descriptor is not None:
                payload["descriptor"] = descriptor
            torch.save(payload, stream)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def load_checkpoint(path, device="cpu"):
    payload = torch.load(path, map_location=device, weights_only=True)
    if "descriptor" in payload:
        from .legacy.runner import restore_legacy

        return restore_legacy(payload, device)
    model = UnifiedRanker(payload["architecture"], payload["vocabulary"]).to(device)
    model.load_state_dict(payload["state_dict"])
    return model.eval()


def _unified_data(source, fixture):
    if fixture:
        rng = np.random.default_rng(31)
        users, items, events = 16, 64, 50
        ratings = pd.DataFrame(
            {
                "userId": np.tile(np.arange(1, users + 1), events),
                "movieId": rng.integers(1, items + 1, users * events),
                "rating": rng.integers(1, 6, users * events),
                "timestamp": np.repeat(np.arange(events), users),
            }
        )
        movies = pd.DataFrame(
            {"movieId": np.arange(1, items + 1), "genres": np.arange(items) % 8}
        )
        return build_samples(ratings, movies)
    return build_samples(
        pd.read_csv(source / "ratings.csv"), pd.read_csv(source / "movies.csv")
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    model_names = sorted(LEGACY_MODELS | UNIFIED_RANKING_MODELS.keys())
    parser.add_argument(
        "--model", nargs="+", choices=[*model_names, "all"], default=["all"]
    )
    parser.add_argument(
        "--data-dir", type=Path, help="Directory containing MovieLens CSV files"
    )
    parser.add_argument(
        "--raw-data-dir", type=Path, help="Root containing dataset subdirectories"
    )
    parser.add_argument(
        "--processed-data-dir", type=Path, help="Root for preprocessed dataset caches"
    )
    parser.add_argument(
        "--smoke", action="store_true", help="Use deterministic sample-sized fixtures"
    )
    parser.add_argument(
        "--limit", type=int, help="Maximum training/test examples per dataset"
    )
    parser.add_argument(
        "--output-dir", type=Path, help="Optional directory for trained checkpoints"
    )
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument(
        "--epochs", type=int, help="Override the model's configured epochs"
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    if min(args.threads, args.batch_size, args.epochs or 1, args.limit or 1) < 1 or (
        args.epochs == 0 or args.limit == 0
    ):
        parser.error("Threads, batch size, epochs and limit must be positive")
    torch.set_num_threads(args.threads)
    load_dotenv(Path.cwd() / ".env")
    raw_data_path = (
        args.raw_data_dir or Path(os.getenv("FUNREC_RAW_DATA_PATH", "data/raw"))
    ).resolve()
    processed_data_path = (
        args.processed_data_dir or Path(os.getenv("FUNREC_PROCESSED_DATA_PATH", "tmp"))
    ).resolve()
    source = args.data_dir or raw_data_path / "ml-latest-small"
    keys = model_names if "all" in args.model else list(dict.fromkeys(args.model))
    unified = None
    failures = []
    for key in keys:
        try:
            if key in UNIFIED_RANKING_MODELS:
                if unified is None:
                    train, test, vocab = _unified_data(source, args.smoke)
                    unified = (
                        {k: v[: args.limit] for k, v in train.items()},
                        {k: v[: args.limit] for k, v in test.items()},
                        vocab,
                    )
                model, scores = run_experiment(
                    key,
                    *unified,
                    batch_size=args.batch_size,
                    epochs=args.epochs or 1,
                    seed=args.seed,
                    device=args.device,
                )
                vocabulary, descriptor = unified[2], None
            else:
                from .legacy.runner import run_legacy

                model, scores, descriptor = run_legacy(
                    key,
                    batch_size=args.batch_size,
                    epochs=args.epochs,
                    seed=args.seed,
                    device=args.device,
                    fixture=args.smoke,
                    limit=args.limit,
                    raw_data_path=raw_data_path,
                    processed_data_path=processed_data_path,
                )
                vocabulary = None
            if args.output_dir:
                save_checkpoint(
                    args.output_dir / f"{key}.pt", model, key, vocabulary, descriptor
                )
            metrics = "  ".join(f"{name}={value:.4f}" for name, value in scores.items())
            print(f"{key:16} {metrics}", flush=True)
        except Exception as error:
            failures.append(key)
            print(
                f"{key}: {type(error).__name__}: {error}", file=sys.stderr, flush=True
            )
            if len(keys) == 1:
                raise
    if failures:
        parser.exit(1, f"Failed ({len(failures)}/{len(keys)}): {', '.join(failures)}\n")
    print(f"Passed {len(keys)}/{len(keys)} models", flush=True)


if __name__ == "__main__":
    main()
