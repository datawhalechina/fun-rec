# 配套代码运行说明

先安装 `uv`（`pip install uv`），再到仓库根目录执行命令。

## 数据下载

- 将 [MovieLens](https://grouplens.org/datasets/movielens/) 的 latest-small 和 1M 分别解压到 `data/raw/ml-latest-small/` 和 `data/raw/ml-1m/`。
- 排序和多任务模型用 [KuaiRand-1K](https://github.com/chongminggao/KuaiRand)，解压到 `data/raw/kuairand/KuaiRand-1K/`。内存紧张时，可以先抽样再预处理。
- 将[电商重排样例](https://github.com/zyhfjx2019/drr/tree/master/dataset)放到 `data/raw/e_commerce/sample_data/`。

数据放在别处时，改下面命令中的路径。也可以复制 [`.env.example`](.env.example) 为 `.env`，给未指定路径的命令设默认值。

## TensorFlow

用 Python 3.10，在 MovieLens latest-small 上运行第 5–6 章的六个模型。终端会打印 AUC、gAUC 和有效用户数。

```bash
uv sync --locked --python 3.10
FUNREC_RAW_DATA_PATH="$PWD/data/raw" FUNREC_PROCESSED_DATA_PATH="$PWD/tmp/tf-cache" \
  uv run --locked python book/test_models.py --model \
  rankmixer tokenmixer_large unimixer onetrans mixformer hyformer
```

## PyTorch

用 Python 3.12，当前锁文件适用于 Linux x86-64 CPU。先跑 `--smoke` 可以省去下载数据的步骤，用合成样本检查 44 个模型能否训练、评估和保存权重。

```bash
uv sync --locked --project torch_project --python 3.12
uv run --project torch_project --locked python scripts/test_torch_models.py \
  --model all --smoke --epochs 1 --batch-size 32 --output-dir tmp/torch-smoke
```

用 MovieLens latest-small 试跑 RankMixer 和 ItemCF。

```bash
uv run --project torch_project --locked python scripts/test_torch_models.py \
  --model rankmixer item_cf --epochs 1 --raw-data-dir data/raw \
  --processed-data-dir tmp/torch-cache --output-dir tmp/torch-models
```

源码见 [TensorFlow](src/funrec/)、[PyTorch](src/funrec_torch/) 和[共用的数据与特征代码](src/funrec_core/)。第 5–6 章的示例参考 [UniRank](https://github.com/salmon1802/UniRank/tree/90bb99a60724e975ec565836266fd86dcad0039d)，许可见 [`LICENSE-UniRank.txt`](LICENSE-UniRank.txt)。

## 电影推荐项目

第 8 章项目的启动步骤见 [项目 README](web_project/README.md)。
