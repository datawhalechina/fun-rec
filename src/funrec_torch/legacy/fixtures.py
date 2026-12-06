"""Small deterministic fixtures exercising original FunRec feature schemas."""

import numpy as np


def schema_fixture(config):
    definitions = config.features.get("features", ())
    rng = np.random.default_rng(902)
    vocabulary = {}

    def sample(n, offset):
        result = {}
        for feature in definitions:
            name = feature["name"]
            default_len = (
                config.features.get("max_seq_len", 20)
                if name.startswith("hist_")
                else 1
            )
            length = feature.get("max_len", default_len)
            if feature.get("type") == "dense":
                shape = (
                    (n, length, feature["dimension"])
                    if length > 1
                    else (n, feature["dimension"])
                )
                values = (
                    rng.integers(0, 5, shape)
                    if name == "tab"
                    else rng.normal(size=shape)
                )
                result[name] = values.astype("float32")
            elif name == "timestamps":
                result[name] = np.broadcast_to(
                    np.arange(length, dtype=np.int64) * 3600, (n, length)
                ).copy()
            elif name == "hist_len":
                result[name] = np.full(n, 8, dtype=np.int64)
            else:
                size = 5 if name == "tab" else (17 if name == "user_id" else 65)
                embedding = feature.get("emb_name", name)
                vocabulary[embedding] = size
                if feature.get("type") == "varlen_sparse" or name.startswith("hist_"):
                    result[name] = rng.integers(1, size, (n, length))
                    result[name][::2, : length // 3] = 0
                    result[name][0] = 0
                else:
                    result[name] = rng.integers(int(name != "tab"), size, n)
        if "user_id" in result:
            result["user_id"] = np.tile(np.arange(1, 9), n // 8)
        if "seq_ids" in result:
            result["pos_ids"] = np.roll(result["seq_ids"], -1, axis=1)
            result["pos_ids"][:, -1] = np.arange(n) % 40 + 1
            result["label_list"] = result["pos_ids"][:, -1]
            result["neg_sample_ids"][:, 0] = result["label_list"]
        if "item_feat_0" in result:
            length = result["item_feat_0"].shape[1]
            mask = np.arange(length)[None] < (length - 1 - np.arange(n) % 4)[:, None]
            for name in (key for key in result if key.startswith("item_feat_")):
                result[name][~mask] = 0
            result["label"] = np.logical_and(
                mask, rng.random((n, length)) < 0.3
            ).astype(np.float32)
        else:
            for index, label in enumerate(config.features.get("task_names", ["label"])):
                if label not in result:
                    result[label] = ((np.arange(n) // 8 + index + offset) % 2).astype(
                        np.float32
                    )
        return result

    train, test = sample(96, 0), sample(32, 1)
    return train, test, vocabulary


def classical_fixture():
    rng = np.random.default_rng(64)
    train = np.asarray(
        [
            (user, item)
            for user in range(1, 33)
            for item in rng.choice(np.arange(1, 65), 18, replace=False)
        ]
    )
    test = np.asarray(
        [
            (user, item)
            for user in range(1, 33)
            for item in rng.choice(np.arange(1, 65), 3, replace=False)
            if item not in train[train[:, 0] == user, 1]
        ]
    )
    return (
        {"features": list(part.T), "labels": np.ones(len(part), dtype=np.float32)}
        for part in (train, test)
    )


def embedding_fixture():
    rng = np.random.default_rng(48)
    train = {
        "hist_movie_id": rng.integers(1, 65, (96, 10)),
        "movie_id": rng.integers(1, 65, 96),
    }
    train["genres"] = train["movie_id"] % 8 + 1
    test = {
        "hist_movie_id": rng.integers(1, 65, (32, 10)),
        "movie_id": rng.integers(1, 65, 32),
    }
    return train, test, {"movie_id": 65, "genres": 9}
