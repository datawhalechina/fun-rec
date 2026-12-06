<div align=center>
  <img src="imgs/wheat.png" width="100%"/>
  <h3>深度推荐算法实践（小麦书）</h3>
  <p>从级联架构到生成式范式</p>
</div>
<div align="center">

中文 | [English](./README_en.md)

</div>

> **注意：本项目仍在开发中，代码与内容更新较为频繁，暂不接受 Pull Request。**
> 如果您有任何建议或问题，欢迎通过 [Issue](https://github.com/datawhalechina/fun-rec/issues) 进行反馈。

本书从级联架构讲到生成式范式。第 1–3 章介绍召回、精排与重排；第 4–7 章讨论生成式推荐基础、物品 Token 化、特征交叉与序列统一建模，以及 OneRec、生成式搜索和 OneReason；第 8 章通过电影推荐系统串起离线训练、在线服务与前端交互。适合具备机器学习基础、希望系统掌握推荐算法原理与工程实践的读者。

## 💻 配套环境与代码

书中讲解算法原理和系统方法，随书代码的安装、数据下载和运行方式在这里维护。第 8 章电影推荐项目的部署步骤见 [`web_project/README.md`](web_project/README.md)。先安装 `uv`（例如 `pip install uv`），以下命令均在仓库根目录执行。TensorFlow 和 PyTorch 使用各自的依赖环境，可以分别运行。

### 数据下载

将 [MovieLens latest-small 和 1M](https://grouplens.org/datasets/movielens/) 分别解压到 `data/raw/ml-latest-small/`、`data/raw/ml-1m/`；运行排序和多任务模型的真实数据实验，还需将 [KuaiRand-1K](https://github.com/chongminggao/KuaiRand) 解压到 `data/raw/kuairand/KuaiRand-1K/`。重排样例来自[电商重排公开数据](https://github.com/zyhfjx2019/drr/tree/master/dataset)，放在 `data/raw/e_commerce/sample_data/`。数据放在其他位置时，可复制 [`.env.example`](.env.example) 为 `.env` 并填写原始数据和预处理缓存的路径。完整的 KuaiRand 预处理可能占用较多内存，可先对原始日志及对应元数据抽样，再使用独立缓存目录运行。

### 分别验证模型代码

TensorFlow 环境使用 Python 3.10。下面的命令在真实 MovieLens latest-small 数据上训练和评估第 5–6 章的六个统一排序示例，输出 AUC、gAUC 和有效用户数；首次运行会生成预处理缓存。

```bash
uv sync --locked --python 3.10
FUNREC_RAW_DATA_PATH="$PWD/data/raw" FUNREC_PROCESSED_DATA_PATH="$PWD/tmp/tf-cache" \
  uv run --locked python book/test_models.py --model \
  rankmixer tokenmixer_large unimixer onetrans mixformer hyformer
```

PyTorch 环境使用 Python 3.12，目前锁定 Linux x86-64 CPU。下面的命令用合成样本检查 44 个已注册模型的训练、评估和 checkpoint 写入，不需要下载数据；`Passed 44/44` 表示运行路径通过，并不代表 44 个模型均已完成真实数据效果验证。

```bash
uv sync --locked --project torch_project --python 3.12
uv run --project torch_project --locked python scripts/test_torch_models.py \
  --model all --smoke --epochs 1 --batch-size 32 --output-dir tmp/torch-smoke
```

需要用真实数据验证 PyTorch 模型时，去掉 `--smoke`，按需指定模型、原始数据目录和独立缓存目录。下面用 MovieLens latest-small 验证 RankMixer 和 ItemCF。

```bash
uv run --project torch_project --locked python scripts/test_torch_models.py \
  --model rankmixer item_cf --epochs 1 --raw-data-dir data/raw \
  --processed-data-dir tmp/torch-cache --output-dir tmp/torch-models
```

TensorFlow 和 PyTorch 的实现分别位于 [`src/funrec/`](src/funrec/) 和 [`src/funrec_torch/`](src/funrec_torch/)。两套实现共用 [`src/funrec_core/`](src/funrec_core/) 中的配置、数据处理、特征和指标代码。第 5–6 章的六个统一模型是可训练的教学实现，未覆盖论文中的全部大规模训练优化。参考的 UniRank 代码固定于[此提交](https://github.com/salmon1802/UniRank/tree/90bb99a60724e975ec565836266fd86dcad0039d)，相关许可与修改说明见 [`LICENSE-UniRank.txt`](LICENSE-UniRank.txt) 和源码文件头。

## 📖 章节目录

前置内容：[前言](https://datawhalechina.github.io/fun-rec/chapter_preface/index.html) · [符号](https://datawhalechina.github.io/fun-rec/chapter_notation/index.html) · [引言：推荐系统是什么](https://datawhalechina.github.io/fun-rec/chapter_0_introduction/index.html)

**级联架构（第 1–3 章）**

- **[1. 快速候选召回](https://datawhalechina.github.io/fun-rec/chapter_1_retrieval/index.html)**：协同过滤、I2I 召回、双塔模型、序列召回、流式索引召回。
- **[2. 精准偏好预测](https://datawhalechina.github.io/fun-rec/chapter_2_ranking/index.html)**：记忆与泛化、特征交叉、序列建模、多目标建模、多场景建模。
- **[3. 重排多样性建模](https://datawhalechina.github.io/fun-rec/chapter_3_rerank/index.html)**：基于贪心算法与个性化模型的重排策略。

**生成式范式与架构演进（第 4–7 章）**

- **[4. 生成式推荐基础](https://datawhalechina.github.io/fun-rec/chapter_4_gr_basic/index.html)**：推荐范式的演进、生成式推荐中的物品 Token 化。
- **[5. 特征交叉架构演进](https://datawhalechina.github.io/fun-rec/chapter_5_feature_crossing/index.html)**：RankMixer、TokenMixer-Large、UG-Sep、UniMixer。
- **[6. 序列与特征统一建模](https://datawhalechina.github.io/fun-rec/chapter_6_unified_modeling/index.html)**：用户级序列建模、OneTrans、MixFormer、HyFormer、Kunlun。
- **[7. 从端到端生成到推理](https://datawhalechina.github.io/fun-rec/chapter_7_gr_e2e/index.html)**：OneRec、OneSug 与 OneSearch、OneReason。

**项目实践**

- **[8. 生产级推荐系统构建](https://datawhalechina.github.io/fun-rec/chapter_9_projects/index.html)**：项目背景、系统架构、离线与在线流程、前端交互、部署运维。


为了方便学习和交流，**我们建立了FunRec学习社区（微信群+知识星球）**，微信群方便大家平时日常交流和讨论，知识星球方便沉淀内容，B站上还有一些早期录制的相关视频[跟技术相关的分享内容都放在了B站](https://space.bilibili.com/431850986/channel/collectiondetail?sid=339597)。由于微信群的二维码只有7天内有效，所以直接加下面这个微信，备注：**Fun-Rec**，会被拉到Fun-Rec交流群，如果觉得微信群比较吵建议直接加知识星球！。

<div align=center> 
<img src="imgs/join_community.png" alt="image-20220408193745249" width="400px";" />
</div>


## 致谢
**核心贡献者**

<table border="0">
  <tbody>
    <tr align="center" >
      <td>
         <a href="https://github.com/ruyiluo"><img width="70" height="70" src="https://github.com/ruyiluo.png?s=40" alt="pic"></a><br>
         <a href="https://github.com/ruyiluo">Ruyi Luo</a> 
        <p><br> 西安电子科技大学硕士 <br> 推荐算法工程师 </p>
      </td>
      <td>
         <a href="https://github.com/bokang-ugent"><img width="70" height="70" src="https://github.com/bokang-ugent.png?s=40" alt="pic"></a><br>
         <a href="https://bokang.io">Bo Kang</a> 
        <p><br> 比利时根特大学访问教授 <br> nobl.ai 联合创始人 </p>
      </td>
    </tr>
  </tbody>
</table>

特别感谢[kenken-xr](https://github.com/kenken-xr)、[swallown1](https://github.com/swallown1)、[Lyons-T](https://github.com/Lyons-T)、[zhongqiangwu960812](https://github.com/zhongqiangwu960812)、[@wangych6](https://github.com/wangych6)、[@morningsky](https://github.com/morningsky)、[@hilbert-yaa](https://github.com/hilbert-yaa)、[@maxxbaba](https://github.com/maxxbaba)、[@pearfl](https://github.com/pearfl)、[@ChungKingExpress](https://github.com/ChungKingExpress)、[@storyandwine](https://github.com/storyandwine)、[@SYC1123](https://github.com/SYC1123)、[@luzixiao](https://github.com/luzixiao)、[@Evan-wyl](https://github.com/Evan-wyl)、[@Sm1les](https://github.com/Sm1les)、[@LSGOMYP](https://github.com/LSGOMYP)等人早期对本项目的帮助与支持。


## 关注我们
<div align=center>
<p>扫描下方二维码关注公众号：Datawhale</p>
<img src="imgs/datawhale_qrcode.jpg" width = "180" height = "180">
</div>

Datawhale，一个专注于AI领域的学习圈子。初衷是for the learner，和学习者一起成长。目前加入学习社群的人数已经数千人，组织了机器学习，深度学习，数据分析，数据挖掘，爬虫，编程，统计学，Mysql，数据竞赛等多个领域的内容学习，微信搜索公众号Datawhale可以加入我们。


## LICENSE
<a rel="license" href="http://creativecommons.org/licenses/by-nc-sa/4.0/"><img alt="知识共享许可协议" style="border-width:0" src="https://img.shields.io/badge/license-CC%20BY--NC--SA%204.0-lightgrey" /></a>
本作品采用<a rel="license" href="http://creativecommons.org/licenses/by-nc-sa/4.0/">知识共享署名-非商业性使用-相同方式共享 4.0 国际许可协议</a>进行许可。
