"""Assemble the public FunRec config from shared and Keras options."""

from copy import deepcopy


def tensorflow_config(shared, *, training, evaluation=None):
    config = deepcopy(shared)
    shared_training = config["training"]
    if "learning_rate" in shared_training:
        shared_training["optimizer_params"] = {
            "learning_rate": shared_training.pop("learning_rate")
        }
    shared_training.update(training)
    if evaluation is not None:
        config["evaluation"].update(evaluation)
    return config
