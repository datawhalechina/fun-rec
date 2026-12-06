"""DIN, DIEN and DSIN interest modeling."""

import torch
from torch import nn
from torch.nn import functional as F

from .common import Embeddings, TargetAttention, masked_mean, masked_softmax, mlp


class AttentiveGRU(nn.Module):
    def __init__(self, width, variant):
        super().__init__()
        self.variant = variant
        self.input = nn.Linear(width, width * 3)
        self.state = nn.Linear(width, width * 3)
        self.gru = nn.GRUCell(width, width) if variant == "AIGRU" else None

    def forward(self, sequence, weights, valid):
        state = sequence.new_zeros(sequence.shape[0], sequence.shape[2])
        for index in range(sequence.shape[1]):
            value = sequence[:, index]
            weight = weights[:, index, None]
            if self.gru is not None:
                candidate = self.gru(value * weight, state)
            else:
                xi_r, xi_z, xi_n = self.input(value).chunk(3, -1)
                hs_r, hs_z, hs_n = self.state(state).chunk(3, -1)
                reset = (xi_r + hs_r).sigmoid()
                update = (
                    weight
                    if self.variant == "AGRU"
                    else weight * (xi_z + hs_z).sigmoid()
                )
                proposed = (xi_n + reset * hs_n).tanh()
                candidate = (1 - update) * state + update * proposed
            state = torch.where(valid[:, index, None], candidate, state)
        return state


class InterestRanker(nn.Module):
    def __init__(self, kind, columns, cfg):
        super().__init__()
        self.kind = kind
        self.bank = Embeddings(columns, linear=cfg.get("linear_logits", True))
        self.fields = self.bank.group("dnn")
        self.source = "last_k_clicked_items"
        self.target = self.bank.columns[self.source].att_key_name or "video_id"
        width = self.bank.width
        out_width = width
        if kind == "dien":
            hidden = cfg.get("interest_hidden_units", 64)
            self.extractor = nn.GRUCell(width, hidden)
            self.project_target = nn.Linear(width, hidden)
            self.attention = TargetAttention(hidden)
            self.evolution = AttentiveGRU(hidden, cfg.get("evolution_type", "AUGRU"))
            self.auxiliary = (
                mlp(hidden + width, (64, 32), 1)
                if cfg.get("use_auxiliary_loss", True)
                else None
            )
            self.aux_weight = cfg.get("auxiliary_loss_weight", 0.1)
            out_width = hidden
        elif kind == "dsin":
            self.session_names = [
                name for name in self.bank.columns if name.startswith("sess_")
            ]
            length = self.bank.columns[self.session_names[0]].max_len
            self.session_bias = nn.Parameter(torch.zeros(len(self.session_names), 1, 1))
            self.step_bias = nn.Parameter(torch.zeros(1, length, 1))
            self.channel_bias = nn.Parameter(torch.zeros(1, 1, width))
            self.use_bias_encoding = cfg.get("bias_encoding", True)
            self.session_attention = nn.MultiheadAttention(
                width, cfg.get("att_head_num", 2), batch_first=True
            )
            self.session_lstm = nn.LSTM(
                width, width, bidirectional=True, batch_first=True
            )
            self.session_projection = nn.Linear(2 * width, width)
            self.attention = TargetAttention(width)
            self.session_target = TargetAttention(width)
            out_width = 2 * width
        else:
            self.attention = TargetAttention(width)

        self.head = mlp(
            len(self.fields) * width + out_width,
            cfg.get("dnn_units", [128, 64]),
            1,
            cfg.get("dropout_rate", 0.1),
        )

    def _extract(self, history, valid):
        state = history.new_zeros(history.shape[0], self.extractor.hidden_size)
        outputs = []
        for step, mask in zip(history.unbind(1), valid.unbind(1)):
            state = torch.where(mask[:, None], self.extractor(step, state), state)
            outputs.append(state)
        return torch.stack(outputs, 1)

    def _sessions(self, x, target):
        seq = torch.stack([self.bank.embed(x, n) for n in self.session_names], 1)
        mask = torch.stack([x[n].ne(0) for n in self.session_names], 1)
        if self.use_bias_encoding:
            seq = seq + self.session_bias + self.step_bias + self.channel_bias
        b, sessions, length, width = seq.shape
        valid = mask.flatten(0, 1)
        seq = seq.reshape(-1, length, width).masked_fill(~valid[..., None], 0.0)
        # Keep one key for entirely padded sessions. Pooling still returns zero.
        safe = valid.clone()
        safe[:, 0] |= ~valid.any(1)
        encoded = self.session_attention(
            seq, seq, seq, key_padding_mask=~safe, need_weights=False
        )[0]
        pooled = masked_mean(encoded, valid).reshape(b, sessions, width)
        session_valid = mask.any(-1)
        contextual = self.session_projection(self.session_lstm(pooled)[0])
        return torch.cat(
            (
                self.attention(target, pooled, session_valid),
                self.session_target(target, contextual, session_valid),
            ),
            -1,
        )

    def forward(self, x):
        target = self.bank.embed(x, self.target).reshape(-1, self.bank.width)
        auxiliary_loss = None
        if self.kind == "dsin":
            summary = self._sessions(x, target)
        else:
            history, valid = self.bank.embed(x, self.source), x[self.source].ne(0)
            if self.kind == "din":
                summary = self.attention(target, history, valid, normalize=False)
            else:
                interests = self._extract(history, valid)
                weight = masked_softmax(
                    self.attention.logits(self.project_target(target), interests), valid
                )
                summary = self.evolution(interests, weight, valid)
                if self.training and self.auxiliary is not None:
                    pair_mask = valid[:, 1:] & valid[:, :-1]
                    previous = interests[:, :-1]
                    positive = history[:, 1:]
                    table = self.bank.tables[self.bank.keys[self.target]]
                    raw_ids = x[self.source][:, 1:]
                    # Sample a different non-padding catalog ID per transition.
                    offset = torch.randint(
                        1,
                        max(2, table.num_embeddings - 1),
                        raw_ids.shape,
                        device=history.device,
                    )
                    negative = table(
                        1 + (raw_ids - 1 + offset) % (table.num_embeddings - 1)
                    )
                    p = self.auxiliary(torch.cat((previous, positive), -1)).squeeze(-1)
                    n = self.auxiliary(torch.cat((previous, negative), -1)).squeeze(-1)
                    auxiliary_loss = (
                        self.aux_weight
                        * ((F.softplus(-p) + F.softplus(n)) * pair_mask).sum()
                        / pair_mask.sum().clamp_min(1)
                    )
        logit = self.head(
            torch.cat((self.bank.flat(x, self.fields, "dnn"), summary), -1)
        ).squeeze(-1)
        logit = logit + self.bank.wide(x)
        return (logit, auxiliary_loss) if auxiliary_loss is not None else logit
