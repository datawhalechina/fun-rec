"""Multi-task and multi-scenario rankers."""

import torch
from torch import nn
from torch.nn import functional as F

from .common import Embeddings, ids, mlp


def mix(gate, experts):
    return (gate.softmax(-1).unsqueeze(-1) * torch.stack(experts, 1)).sum(1)


class CGC(nn.Module):
    def __init__(self, inputs, tasks, cfg, last):
        super().__init__()
        self.last = last
        self.tasks = tasks
        task_count, shared_count = (
            cfg.get("task_expert_num", 4),
            cfg.get("shared_expert_num", 2),
        )
        hidden = cfg.get("task_expert_dnn_units", [128, 64])
        shared = cfg.get("shared_expert_dnn_units", [128, 64])
        self.output_width = hidden[-1]
        self.task = nn.ModuleList(
            nn.ModuleList(mlp(inputs, hidden) for _ in range(task_count))
            for _ in range(tasks)
        )
        self.shared = nn.ModuleList(
            mlp(inputs, shared[:-1], hidden[-1]) for _ in range(shared_count)
        )
        self.gates = nn.ModuleList(
            mlp(
                inputs,
                cfg.get("task_gate_dnn_units", [128, 64]),
                task_count + shared_count,
            )
            for _ in range(tasks)
        )
        if not last:
            self.shared_gate = mlp(
                inputs,
                cfg.get("shared_gate_dnn_units", [128, 64]),
                tasks * task_count + shared_count,
            )

    def forward(self, streams):
        shared = [model(streams[-1]) for model in self.shared]
        task = [[model(x) for model in models] for models, x in zip(self.task, streams)]
        output = [
            mix(gate(x), group + shared)
            for gate, x, group in zip(self.gates, streams, task)
        ]
        if not self.last:
            output.append(
                mix(
                    self.shared_gate(streams[-1]),
                    [z for group in task for z in group] + shared,
                )
            )
        return output


class TaskRanker(nn.Module):
    def __init__(self, kind, columns, cfg, tasks):
        super().__init__()
        self.kind, self.tasks = kind, tasks
        group = kind if kind in {"shared_bottom", "mmoe", "ple"} else "dnn"
        self.bank = Embeddings(columns)
        self.fields = self.bank.group(group)
        dim = len(self.fields) * self.bank.width
        dropout = cfg.get("dropout_rate", 0.1)
        if kind == "shared_bottom":
            units = cfg.get("share_dnn_units", [128, 64])
            self.bottom = mlp(dim, units, dropout=dropout)
            dim = units[-1]
        elif kind == "mmoe":
            units = cfg.get("expert_dnn_units", [128, 64])
            count = cfg.get("expert_nums", 4)
            self.experts = nn.ModuleList(
                mlp(dim, units, dropout=dropout) for _ in range(count)
            )
            self.gates = nn.ModuleList(
                mlp(dim, cfg.get("gate_dnn_units", [128, 64]), count) for _ in tasks
            )
            dim = units[-1]
        elif kind == "ple":
            depth = cfg.get("ple_level_nums", 1)
            self.levels = nn.ModuleList()
            for index in range(depth):
                level = CGC(dim, len(tasks), cfg, last=index == depth - 1)
                self.levels.append(level)
                dim = level.output_width
        self.towers = nn.ModuleList(
            mlp(dim, cfg.get("task_tower_dnn_units", [128, 64]), 1, dropout)
            for _ in tasks
        )

    def forward(self, x):
        features = self.bank.flat(x, self.fields)
        streams = [features] * len(self.tasks)
        if self.kind == "shared_bottom":
            streams = [self.bottom(features)] * len(self.tasks)
        elif self.kind == "mmoe":
            experts = [model(features) for model in self.experts]
            streams = [mix(gate(features), experts) for gate in self.gates]
        elif self.kind == "ple":
            streams.append(features)
            for level in self.levels:
                streams = level(streams)
        logits = [tower(z).squeeze(-1) for tower, z in zip(self.towers, streams)]
        if self.kind == "esmm":
            # logit(sigmoid(CTR) * sigmoid(CVR)), stable even for extreme logits.
            ctr, cvr = logits
            logits[1] = (
                ctr
                + cvr
                - torch.logsumexp(torch.stack((ctr, cvr, torch.zeros_like(ctr))), 0)
            )
        return dict(zip(self.tasks, logits))


class DomainLinear(nn.Module):
    def __init__(self, domains, inputs, outputs):
        super().__init__()
        self.weight = nn.Parameter(torch.empty(outputs, inputs))
        nn.init.xavier_uniform_(self.weight)
        self.domain_weight = nn.Parameter(torch.ones(domains, outputs, inputs))
        self.bias = nn.Parameter(torch.zeros(outputs))
        self.domain_bias = nn.Parameter(torch.zeros(domains, outputs))

    def forward(self, x, domain):
        return (
            torch.einsum("bdi,bi->bd", self.weight * self.domain_weight[domain], x)
            + self.bias
            + self.domain_bias[domain]
        )


class STAR(nn.Module):
    def __init__(self, columns, cfg):
        super().__init__()
        self.bank = Embeddings(columns, linear=cfg.get("linear_logits", False))
        self.fields = self.bank.group("dnn")
        self.domain = cfg.get("domain_feature_name", "tab")
        count = max(
            cfg.get("num_domains", 5), self.bank.columns[self.domain].vocab_size
        )
        width = len(self.fields) * self.bank.width
        self.norms = nn.ModuleList(nn.BatchNorm1d(width) for _ in range(count))
        units = cfg.get("star_dnn_units", [128, 64])
        self.star = nn.ModuleList(
            DomainLinear(count, a, b) for a, b in zip([width, *units], units)
        )
        self.head = nn.Linear(units[-1], 1)
        self.aux = mlp(width + self.bank.width, cfg.get("aux_dnn_units", [128, 64]), 1)

    def forward(self, x):
        features = self.bank.flat(x, self.fields, "dnn")
        domain = ids(x, self.domain)
        z = torch.zeros_like(features)
        for index, normalization in enumerate(self.norms):
            mask = domain == index
            values = features[mask]
            if len(values):
                z[mask] = (
                    normalization(values)
                    if len(values) > 1 or not self.training
                    else (
                        F.batch_norm(
                            values,
                            normalization.running_mean,
                            normalization.running_var,
                            normalization.weight,
                            normalization.bias,
                        )
                    )
                )
        for layer in self.star:
            z = layer(z, domain).relu()
        domain_feature = self.bank.embed(x, self.domain).reshape(len(domain), -1)
        return (
            self.head(z) + self.aux(torch.cat((features, domain_feature), -1))
        ).squeeze(-1) + self.bank.wide(x)


class HMoE(nn.Module):
    def __init__(self, columns, cfg):
        super().__init__()
        self.bank = Embeddings(columns, linear=cfg.get("linear_logits", True))
        self.domain = cfg.get("domain_feature_name", "tab")
        self.fields = self.bank.group("dnn")
        dim = len(self.fields) * self.bank.width
        self.count = max(
            cfg.get("num_domains", 5), self.bank.columns[self.domain].vocab_size
        )
        units = cfg.get("shared_expert_dnn_units", [256, 128])
        experts = cfg.get("shared_expert_nums", 5)
        self.experts = nn.ModuleList(mlp(dim, units) for _ in range(experts))
        self.gates = nn.ModuleList(
            mlp(dim, cfg.get("gate_dnn_units", [256, 128]), experts)
            for _ in range(1 if cfg.get("share_gate") else self.count)
        )
        tower = cfg.get("domain_tower_units", [128, 64])
        self.towers = nn.ModuleList(mlp(units[-1], tower) for _ in range(self.count))
        self.weights = nn.ModuleList(
            mlp(dim, cfg.get("domain_weight_units", [128])[:-1], self.count)
            for _ in range(1 if cfg.get("share_domain_w") else self.count)
        )
        self.head = nn.Linear(tower[-1], 1)

    def forward(self, x):
        features = self.bank.flat(x, self.fields, "dnn")
        domain = ids(x, self.domain)
        experts = [m(features) for m in self.experts]
        tower = torch.stack(
            [
                model(mix(self.gates[i % len(self.gates)](features), experts))
                for i, model in enumerate(self.towers)
            ],
            1,
        )
        weights = torch.stack(
            [self.weights[i % len(self.weights)](features) for i in range(self.count)],
            1,
        )
        weights = weights[
            torch.arange(len(domain), device=domain.device), domain
        ].softmax(-1)
        own = F.one_hot(domain, self.count).bool()[..., None]
        fused = (torch.where(own, tower, tower.detach()) * weights[..., None]).sum(1)
        return self.head(fused).squeeze(-1) + self.bank.wide(x)


class AdaptiveLinear(nn.Module):
    """Generate dense or low-rank layer parameters from the domain vector."""

    def __init__(self, inputs, outputs, context, cfg):
        super().__init__()
        self.outputs, self.inputs = outputs, inputs
        self.shared = cfg.get("use_uv_shared", True)
        self.factorized = self.shared or cfg.get("use_mf_p", True)
        self.rank = min(inputs, outputs, cfg.get("mf_k", 4))
        if self.factorized:
            rank = self.rank
            if self.shared:
                self.left, self.right = (
                    nn.Linear(inputs, rank, False),
                    nn.Linear(rank, outputs, False),
                )
                self.generate = nn.Linear(context, rank * rank + outputs)
            else:
                self.generate = nn.Linear(
                    context, inputs * rank + rank * outputs + outputs
                )
        else:
            self.generate = nn.Linear(context, outputs * inputs + outputs)

    def forward(self, x, context):
        kernel, bias = self.generate(context).split(
            [self.generate.out_features - self.outputs, self.outputs], -1
        )
        if self.shared:
            kernel = kernel.reshape(-1, self.rank, self.rank)
            z = self.right(torch.bmm(kernel, self.left(x)[..., None]).squeeze(-1))
        elif self.factorized:
            left, right = kernel.split(
                [self.rank * self.inputs, self.rank * self.outputs], -1
            )
            z = torch.bmm(left.reshape(-1, self.rank, self.inputs), x[..., None])
            z = torch.bmm(right.reshape(-1, self.outputs, self.rank), z).squeeze(-1)
        else:
            z = torch.bmm(
                kernel.reshape(-1, self.outputs, self.inputs), x[..., None]
            ).squeeze(-1)
        return z + bias


class APG(nn.Module):
    def __init__(self, columns, cfg, tasks):
        super().__init__()
        self.tasks = tasks
        self.bank = Embeddings(columns, linear=cfg.get("linear_logits", False))
        self.fields = self.bank.group("dnn")
        self.domains = self.bank.group(cfg.get("scene_group_name", "domain"))
        hidden = cfg.get("apg_dnn_units", [256, 128])
        width = self.bank.width
        self.context = nn.Linear(width * len(self.domains), cfg.get("scene_emb_dim", 8))
        self.towers = nn.ModuleList(
            nn.ModuleList(
                AdaptiveLinear(a, b, self.context.out_features, cfg)
                for a, b in zip([len(self.fields) * width, *hidden], [*hidden, 1])
            )
            for _ in tasks
        )
        self.drop = nn.Dropout(cfg.get("dropout", 0.2))

    def forward(self, x):
        features = self.bank.flat(x, self.fields, "dnn")
        domain = self.context(self.bank.flat(x, self.domains, "domain"))
        result = {}
        for task, layers in zip(self.tasks, self.towers):
            hidden = features
            for layer in layers[:-1]:
                hidden = self.drop(layer(hidden, domain).relu())
            result[task] = layers[-1](hidden, domain).squeeze(-1) + self.bank.wide(x)
        return result


class GateNU(nn.Module):
    def __init__(self, inputs, outputs):
        super().__init__()
        self.gate = mlp(inputs, (outputs,), outputs)

    def forward(self, x):
        return 2 * self.gate(x).sigmoid()


class PEPNet(nn.Module):
    def __init__(self, columns, cfg, tasks):
        super().__init__()
        self.tasks = tasks
        self.bank = Embeddings(columns, linear=cfg.get("linear_logits", False))
        self.fields = self.bank.group("dnn")
        self.domain = self.bank.group("epnet")
        self.personal = self.bank.group("pepnet")
        width = self.bank.width
        dim = len(self.fields) * width
        self.epnet = GateNU(dim + len(self.domain) * width, dim)
        hidden = cfg.get("pepnet_dnn_units", [128, 64])
        personal_dim = dim + len(self.personal) * width
        self.ppnet = nn.ModuleList(
            nn.ModuleList(GateNU(personal_dim, h) for h in hidden) for _ in tasks
        )
        self.towers = nn.ModuleList(
            nn.ModuleList(nn.Linear(a, b) for a, b in zip([dim, *hidden], [*hidden, 1]))
            for _ in tasks
        )
        self.drop = nn.Dropout(cfg.get("pepnet_dropout", 0.1))

    def forward(self, x):
        features = self.bank.flat(x, self.fields, "dnn")
        domain = self.bank.flat(x, self.domain, "epnet")
        embeddings = features * self.epnet(torch.cat((domain, features.detach()), -1))
        context = torch.cat(
            (self.bank.flat(x, self.personal, "pepnet"), embeddings.detach()), -1
        )
        result = {}
        for task, layers, gates in zip(self.tasks, self.towers, self.ppnet):
            hidden = embeddings
            for layer, gate in zip(layers[:-1], gates):
                hidden = self.drop(layer(hidden).relu() * gate(context))
            result[task] = layers[-1](hidden).squeeze(-1) + self.bank.wide(x)
        return result


class MetaUnit(nn.Module):
    def __init__(self, width, condition, depth):
        super().__init__()
        self.width = width
        self.generate = mlp(
            condition, [max(width, condition)] * max(0, depth - 1), width * (width + 1)
        )

    def forward(self, x, condition):
        weight, bias = self.generate(condition).split((self.width**2, self.width), -1)
        return torch.bmm(x, weight.reshape(-1, self.width, self.width)) + bias[:, None]


class M2M(nn.Module):
    def __init__(self, columns, cfg, tasks):
        super().__init__()
        self.tasks = tasks
        self.bank = Embeddings(columns, linear=cfg.get("linear_logits", True))
        self.fields = self.bank.group("dnn")
        self.domain = self.bank.group(cfg.get("domain_group_name", "domain"))
        self.user = self.bank.group("user")
        width = self.bank.width
        view, scene = cfg.get("view_dim", 32), cfg.get("scenario_dim", 16)
        depth = cfg.get("meta_unit_depth", 3)
        self.scenario = mlp((len(self.domain) + len(self.user)) * width, (scene,))
        self.experts = nn.ModuleList(
            mlp(len(self.fields) * width, (view,))
            for _ in range(cfg.get("num_experts", 4))
        )
        self.task_views = nn.Parameter(torch.empty(len(tasks), view))
        nn.init.xavier_uniform_(self.task_views)
        self.meta_attention = MetaUnit(view, scene + view, depth)
        self.attention_head = nn.Linear(view, 1)
        self.shared = cfg.get("meta_unit_shared", True)
        layer_count = cfg.get("meta_tower_depth", 3)
        self.meta_tower = nn.ModuleList(
            [
                nn.ModuleList(
                    MetaUnit(view, scene, depth)
                    for _ in range(1 if self.shared else layer_count)
                )
                for _ in tasks
            ]
        )
        self.depth = layer_count
        self.heads = nn.ModuleList(nn.Linear(view, 1) for _ in tasks)

    def forward(self, x):
        features = self.bank.flat(x, self.fields, "dnn")
        sources = [self.bank.flat(x, self.domain, "domain")]
        if self.user:
            sources.append(self.bank.flat(x, self.user, "user"))
        scenario = self.scenario(torch.cat(sources, -1))
        experts = torch.stack([model(features) for model in self.experts], 1)
        result = {}
        for task, view, layers, head in zip(
            self.tasks, self.task_views, self.meta_tower, self.heads
        ):
            cond = torch.cat((scenario, view.expand(features.shape[0], -1)), -1)
            meta = self.meta_attention(experts, cond)
            weights = self.attention_head(F.leaky_relu(meta)).softmax(1)
            z = (weights * experts).sum(1, keepdim=True)
            for index in range(self.depth):
                z = F.leaky_relu(z + layers[index % len(layers)](z, scenario))
            result[task] = head(z[:, 0]).squeeze(-1) + self.bank.wide(x)
        return result
