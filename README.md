<div align=center>
  <img src="imgs/wheat.png" width="100%"/>
  <h3>深度推荐算法实践（小麦书）</h3>
  <p>从级联架构到生成式范式</p>
</div>
<div align="center">

中文 | [English](./README_en.md)

</div>

> 项目还在更新，暂不接受 Pull Request。有问题或建议，欢迎提 [Issue](https://github.com/datawhalechina/fun-rec/issues)。

小麦书从召回、精排和重排讲起，再看生成式推荐怎么做。最后一章做一个电影推荐系统，从训练模型到网页上显示推荐结果。

## 📖 章节目录

前置内容：[前言](book/chapter_preface/index.md) · [符号](book/chapter_notation/index.md) · [引言：推荐系统是什么](book/chapter_0_introduction/index.md)

**级联架构（第 1–3 章）**

- **[1. 快速候选召回](book/chapter_1_retrieval/index.md)**：协同过滤、I2I 召回、双塔模型、序列召回、流式索引召回。
- **[2. 精准偏好预测](book/chapter_2_ranking/index.md)**：记忆与泛化、特征交叉、序列建模、多目标建模、多场景建模。
- **[3. 重排多样性建模](book/chapter_3_rerank/index.md)**：基于贪心算法与个性化模型的重排策略。

**生成式范式与架构演进（第 4–7 章）**

- **[4. 生成式推荐基础](book/chapter_4_gr_basic/index.md)**：推荐范式的演进、生成式推荐中的物品 Token 化。
- **[5. 特征交叉架构演进](book/chapter_5_feature_crossing/index.md)**：RankMixer、TokenMixer-Large、UG-Sep、UniMixer。
- **[6. 序列与特征统一建模](book/chapter_6_unified_modeling/index.md)**：用户级序列建模、OneTrans、MixFormer、HyFormer、Kunlun。
- **[7. 从端到端生成到推理](book/chapter_7_gr_e2e/index.md)**：OneRec、OneSug 与 OneSearch、OneReason。

**项目实践**

- **[8. 生产级推荐系统构建](book/chapter_9_projects/index.md)**：项目背景、系统架构、离线与在线流程、前端交互、部署运维。

[配套代码运行说明](RUNNING.md)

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


## 引用

如果您在文章、课件、演示文稿或项目中引用了本书的内容、代码或插图，请按照 CC BY-NC-SA 4.0 协议注明出处，例如：

> 图源：罗如意、康博，《深度推荐算法实践：从级联架构到生成式范式》，https://datawhalechina.github.io/fun-rec/（CC BY-NC-SA 4.0）

如需用于商业用途或出版物转载，请提前联系作者获取授权。

学术论文或技术报告可使用以下 BibTeX 引用：

```bibtex
@book{luo2026funrec,
  title  = {深度推荐算法实践：从级联架构到生成式范式},
  author = {罗如意 and 康博},
  year   = {2026},
  url    = {https://datawhalechina.github.io/fun-rec/},
  note   = {Datawhale Open-Source Book}
}
```


## LICENSE
<a rel="license" href="http://creativecommons.org/licenses/by-nc-sa/4.0/"><img alt="知识共享许可协议" style="border-width:0" src="https://img.shields.io/badge/license-CC%20BY--NC--SA%204.0-lightgrey" /></a>
本作品采用<a rel="license" href="http://creativecommons.org/licenses/by-nc-sa/4.0/">知识共享署名-非商业性使用-相同方式共享 4.0 国际许可协议</a>进行许可。
