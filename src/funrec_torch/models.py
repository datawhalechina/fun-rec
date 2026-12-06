"""Binary ranking heads for the six PyTorch architectures."""

import torch
from torch import nn

from funrec_core.unified_ranking import CONTEXT_FIELDS, EMBEDDING_DIM, HISTORY_LENGTH

from .mixers import FeatureMixer, UniMixer
from .sequence import HyFormer, MixFormer, OneTrans


class UnifiedRanker(nn.Module):
    def __init__(self, architecture, vocabulary, embedding_dim=EMBEDDING_DIM, width=24,
                 token_count=4, depth=2, heads=4, query_count=2, reduction=0.5,
                 hidden_units=32):
        super().__init__()
        if min(width, token_count, depth, heads, query_count, embedding_dim, hidden_units) < 1:
            raise ValueError("Dimensions and layer counts must be positive")
        if architecture in {"rankmixer", "tokenmixer_large", "mixformer"} and width % token_count:
            raise ValueError("Token width must be divisible by the token count")
        if architecture in {"rankmixer", "tokenmixer_large", "onetrans", "hyformer"} and width % heads:
            raise ValueError("Token width must be divisible by the head count")
        if architecture == "hyformer" and width % (token_count + query_count):
            raise ValueError("HyFormer width must be divisible by the combined token count")
        if architecture == "tokenmixer_large" and token_count < 2:
            raise ValueError("TokenMixer-Large needs a global token and at least one group token")
        if not 0 <= reduction < 1:
            raise ValueError("OneTrans reduction must be in [0, 1)")

        self.embeddings = nn.ModuleDict({
            key: nn.Embedding(vocabulary[key], embedding_dim, padding_idx=0)
            for key in (*CONTEXT_FIELDS, "history_actions")
        })
        self.project_history = nn.Linear(embedding_dim, width)
        self.positions = None
        if architecture in {"onetrans", "hyformer"}:
            self.positions = nn.Parameter(torch.empty(HISTORY_LENGTH, width))
            nn.init.xavier_uniform_(self.positions)

        inputs = len(CONTEXT_FIELDS) * embedding_dim
        output_width = width
        if architecture in {"rankmixer", "tokenmixer_large"}:
            self.interaction = FeatureMixer(inputs, embedding_dim, width, token_count, depth,
                                            heads, token_mixer=architecture == "tokenmixer_large")
        elif architecture == "unimixer":
            self.interaction = UniMixer(inputs, HISTORY_LENGTH, width, token_count, depth)
            output_width *= token_count
        elif architecture == "onetrans":
            self.interaction = OneTrans(inputs, width, token_count, depth, heads, reduction)
            output_width *= token_count
        elif architecture == "mixformer":
            self.interaction = MixFormer(inputs, width, token_count, depth)
        elif architecture == "hyformer":
            self.interaction = HyFormer(inputs, width, token_count, depth, heads, query_count)
        else:
            raise ValueError(f"Unknown unified architecture: {architecture}")
        self.hidden = nn.Linear(output_width, hidden_units)
        self.score = nn.Linear(hidden_units, 1)

    def forward(self, features):
        fields = torch.stack([self.embeddings[key](features[key]) for key in CONTEXT_FIELDS], dim=1)
        items = features["history_items"]
        candidate = self.embeddings["item_id"](features["item_id"])
        history = self.embeddings["item_id"](items)
        history = self.project_history(history + self.embeddings["history_actions"](features["history_actions"]))
        if self.positions is not None:
            history = history + self.positions
        valid = items.ne(0)
        history = history.masked_fill(~valid[..., None], 0)
        encoded = self.interaction(fields, candidate, history, valid)
        return self.score(self.hidden(encoded).relu()).squeeze(-1)
