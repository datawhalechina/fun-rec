"""Chronological MovieLens rating prediction for the unified ranking examples."""

import pickle
from collections import defaultdict, deque
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd


DATASET_NAME = "ml_latest_small_unified_ranking"
HISTORY_LENGTH = 20
CONTEXT_FIELDS = ("user_id", "item_id", "genre_id")
EMBEDDING_DIM = 12
UNIFIED_RANKING_MODELS = {
    "rankmixer": "RankMixer",
    "tokenmixer_large": "TokenMixer-Large",
    "unimixer": "UniMixer",
    "onetrans": "OneTrans",
    "mixformer": "MixFormer",
    "hyformer": "HyFormer",
}


def _encode_from_train(values, split):
    # 0 is padding, 1 is an unknown category, and known IDs start at 2.
    vocabulary = pd.Index(pd.unique(values[:split]))
    indices = vocabulary.get_indexer(values)
    return (indices + 2).astype(np.int32), len(vocabulary) + 2


def build_samples(ratings, movies):
    """Construct right-aligned histories before revealing labels at each timestamp."""
    events = ratings.sort_values("timestamp", kind="stable").reset_index(drop=True)
    times = events["timestamp"].to_numpy()
    if len(times) < 2:
        raise ValueError("Unified ranking requires at least two ratings")
    split = int(np.searchsorted(times, times[int(0.8 * len(times))], side="left"))
    if not 0 < split < len(times):
        raise ValueError("MovieLens ratings cannot be split by timestamp")

    # Treat the complete genre combination as one categorical feature.
    genres = movies.set_index("movieId")["genres"]
    fields = (events["userId"], events["movieId"],
              events["movieId"].map(genres).fillna("(unknown)"))
    samples = {}
    vocab_sizes = {}
    for name, values in zip(CONTEXT_FIELDS, fields):
        samples[name], vocab_sizes[name] = _encode_from_train(values, split)

    labels = (events["rating"].to_numpy() >= 4.0).astype(np.float32)
    raw_users = events["userId"].to_numpy()
    items = samples["item_id"]
    history_items = np.zeros((len(events), HISTORY_LENGTH), dtype=np.int32)
    history_actions = np.zeros_like(history_items)
    history = defaultdict(lambda: deque(maxlen=HISTORY_LENGTH))
    boundaries = np.r_[0, np.flatnonzero(times[1:] != times[:-1]) + 1, len(times)]
    for start, end in zip(boundaries[:-1], boundaries[1:]):
        for index in range(start, end):
            previous = history[raw_users[index]]
            if previous:
                history_items[index, -len(previous):], history_actions[index, -len(previous):] = zip(*previous)
        for index in range(start, end):
            history[raw_users[index]].append((items[index], int(labels[index]) + 1))

    # Keep actual user identities for gAUC, including users unseen in training.
    # This field is for evaluation only and is separate from the model's user ID.
    samples.update(history_items=history_items, history_actions=history_actions,
                   label=labels, eval_user_id=raw_users)
    vocab_sizes["history_actions"] = 3
    return (
        {name: values[:split] for name, values in samples.items()},
        {name: values[split:] for name, values in samples.items()},
        vocab_sizes,
    )


def _save_pickle(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            pickle.dump(data, stream, protocol=pickle.HIGHEST_PROTOCOL)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def preprocess(input_path: Path, output_path: Path):
    ratings = pd.read_csv(input_path / "ratings.csv")
    movies = pd.read_csv(input_path / "movies.csv")
    train, test, sizes = build_samples(ratings, movies)
    _save_pickle(output_path / "feature_dict" / f"{DATASET_NAME}.pkl", sizes)
    _save_pickle(output_path / "train_eval_sample_final" / f"{DATASET_NAME}.pkl",
                 {"train": train, "test": test})
