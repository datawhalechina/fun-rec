"""FunRec recommendation training and evaluation."""

from importlib import import_module

__version__ = "0.1.0"
_EXPORTS = {
    "load_config": ".config",
    "load_data": ".data.loaders",
    "prepare_features": ".features.processors",
    "train_model": ".training.trainer",
    "evaluate_model": ".evaluation",
    "build_model_comparison_table": ".utils",
    "run_experiment": ".experiment",
    "compare_models": ".experiment",
}
__all__ = list(_EXPORTS)


def __getattr__(name):
    if name not in _EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(_EXPORTS[name], __name__), name)
    globals()[name] = value
    return value
