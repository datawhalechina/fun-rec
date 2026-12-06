"""Native PyTorch implementations keyed by the original FunRec registry."""

from .classical import CollaborativeFilter, ItemEmbedding
from .interest import InterestRanker
from .multitask import APG, M2M, STAR, HMoE, PEPNet, TaskRanker
from .ranking import CrossingRanker
from .rerank import Reranker
from .retrieval import FactorModel, HistoryTower, PointwiseTower, SequentialRanker

CROSSING = {
    "afm",
    "autoint",
    "dcn",
    "deepfm",
    "fibinet",
    "fm",
    "nfm",
    "pnn",
    "wide_deep",
    "xdeepfm",
}
INTEREST = {"din", "dien", "dsin"}
TASKS = {"esmm", "mmoe", "ple", "shared_bottom"}
SCENARIOS = {"apg": APG, "hmoe": HMoE, "m2m": M2M, "pepnet": PEPNet, "star": STAR}
FACTOR = {"funksvd", "biassvd"}
POINTWISE = {"dssm", "fm_recall"}
HISTORY = {"youtubednn", "mind", "sdm"}
SEQUENTIAL = {"sasrec", "hstu"}
CLASSICAL = {"item_cf", "user_cf", "swing"}
EMBEDDING = {"item2vec", "eges"}
RERANK = {"prm", "prs"}
RANKING = CROSSING | INTEREST | TASKS | SCENARIOS.keys()
LEGACY_MODELS = (
    RANKING | FACTOR | POINTWISE | HISTORY | SEQUENTIAL | CLASSICAL | EMBEDDING | RERANK
)


def build_model(name, columns, params, tasks, item_count=None, genres=None):
    if name in CROSSING:
        return CrossingRanker(name, columns, params)
    if name in INTEREST:
        return InterestRanker(name, columns, params)
    if name in TASKS:
        return TaskRanker(name, columns, params, tasks)
    if name in SCENARIOS:
        constructor = SCENARIOS[name]
        return (
            constructor(columns, params)
            if name in {"hmoe", "star"}
            else constructor(columns, params, tasks)
        )
    if name in FACTOR:
        return FactorModel(name, columns, params)
    if name in POINTWISE:
        return PointwiseTower(name, columns, params)
    if name in HISTORY:
        return HistoryTower(name, columns, params)
    if name in SEQUENTIAL:
        return SequentialRanker(name, columns, params)
    if name in CLASSICAL:
        return CollaborativeFilter(name, params)
    if name in EMBEDDING:
        return ItemEmbedding(name, item_count, params, genres)
    if name in RERANK:
        return Reranker(name, columns, params)
    raise KeyError(f"Unknown original FunRec model: {name}")
