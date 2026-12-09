<div align=center>
  <img src="imgs/wheat.png" width="100%"/>
  <h3>Deep Recommendation Algorithms in Practice（wheat-book）</h3>
  <p>From Cascade Architecture to Generative Paradigm</p>
</div>
<div align="center">

English | [中文](./README.md)

</div>

> **Note: This project is still under development and is being updated frequently. Pull Requests are not accepted at this moment.**
> If you have any suggestions or encounter any issues, please feel free to provide feedback via [Issue](https://github.com/datawhalechina/fun-rec/issues).

This book traces recommendation systems from cascade architectures to generative approaches. Chapters 1–3 cover retrieval, ranking, and re-ranking. Chapters 4–7 cover generative recommendation fundamentals, item tokenization, feature crossing and unified sequence modeling, followed by OneRec, generative search, and OneReason. Chapter 8 connects offline training, online serving, and frontend interaction through a movie recommendation system. It is intended for readers with a machine learning background who want to understand both recommendation algorithms and their engineering practice.

## 📖 Table of Contents

Front matter: [Preface](book/chapter_preface/index.md) · [Notation](book/chapter_notation/index.md) · [Introduction: What Is a Recommendation System?](book/chapter_0_introduction/index.md)

**Cascade architecture (Chapters 1–3)**

- **[1. Fast Candidate Retrieval](book/chapter_1_retrieval/index.md)**: collaborative filtering, I2I retrieval, two-tower models, sequential retrieval, and streaming-index retrieval.
- **[2. Precise Preference Prediction](book/chapter_2_ranking/index.md)**: memorization and generalization, feature crossing, sequence modeling, multi-objective modeling, and multi-scenario modeling.
- **[3. Re-ranking and Diversity Modeling](book/chapter_3_rerank/index.md)**: greedy and personalized re-ranking strategies.

**Generative approaches and architecture evolution (Chapters 4–7)**

- **[4. Foundations of Generative Recommendation](book/chapter_4_gr_basic/index.md)**: the evolution of recommendation paradigms and item tokenization.
- **[5. Evolution of Feature-Crossing Architectures](book/chapter_5_feature_crossing/index.md)**: RankMixer, TokenMixer-Large, UG-Sep, and UniMixer.
- **[6. Unified Sequence and Feature Modeling](book/chapter_6_unified_modeling/index.md)**: user-level sequence modeling, OneTrans, MixFormer, HyFormer, and Kunlun.
- **[7. From End-to-End Generation to Reasoning](book/chapter_7_gr_e2e/index.md)**: OneRec, OneSug and OneSearch, and OneReason.

**System project**

- **[8. Building a Production-Grade Recommendation System](book/chapter_9_projects/index.md)**: project goals, system architecture, offline and online pipelines, frontend interaction, deployment, and operations.

We also establish a **FunRec learning community (WeChat group + knowledge planet)**, where the WeChat group is convenient for daily communication and discussion, and the knowledge planet is convenient for content retention. Some early recorded videos related to technology are also on Bilibili [All technical sharing content is on Bilibili](https://space.bilibili.com/431850986/channel/collectiondetail?sid=339597). Since the WeChat group's QR code is only valid for 7 days, just add the following WeChat Code, with remark: **Fun-Rec**, you will be added into a Fun-Rec discussion group. If you think the WeChat group is too noisy, it is recommended to add the knowledge planet directly!

<div align=center> 
<img src="imgs/join_community.png" alt="image-20220408193745249" width="400px";" />
</div>


## Thanks
**Core Contributors**

<table border="0">
  <tbody>
    <tr align="center" >
      <td>
         <a href="https://github.com/ruyiluo"><img width="70" height="70" src="https://github.com/ruyiluo.png?s=40" alt="pic"></a><br>
         <a href="https://github.com/ruyiluo">Ruyi Luo</a> 
        <p><br> MSc, Xidian University <br> Senior Recommendation Algorithm Engineer </p>
      </td>
      <td>
         <a href="https://github.com/bokang-ugent"><img width="70" height="70" src="https://github.com/bokang-ugent.png?s=40" alt="pic"></a><br>
         <a href="https://bokang.io">Bo Kang</a> 
        <p><br> Visiting Professor, Ghent University <br> Co-founder of nobl.ai </p>
      </td>
    </tr>
  </tbody>
</table>

Special thanks to [kenken-xr](https://github.com/kenken-xr)、[swallown1](https://github.com/swallown1)、[Lyons-T](https://github.com/Lyons-T)、[zhongqiangwu960812](https://github.com/zhongqiangwu960812)、[@wangych6](https://github.com/wangych6)、[@morningsky](https://github.com/morningsky)、[@hilbert-yaa](https://github.com/hilbert-yaa)、[@maxxbaba](https://github.com/maxxbaba)、[@pearfl](https://github.com/pearfl)、[@ChungKingExpress](https://github.com/ChungKingExpress)、[@storyandwine](https://github.com/storyandwine)、[@SYC1123](https://github.com/SYC1123)、[@luzixiao](https://github.com/luzixiao)、[@Evan-wyl](https://github.com/Evan-wyl)、[@Sm1les](https://github.com/Sm1les)、[@LSGOMYP](https://github.com/LSGOMYP) for their early help and support to this project.


## Follow Us
<div align=center>
<p>Scan the QR code below to follow the Datawhale Official Account</p>
<img src="imgs/datawhale_qrcode.jpg" width = "180" height = "180">
</div>

Datawhale, a learning community focused on the field of AI. Our mission is for the learner, and grow together with learners. Currently, there are thousands of people have joined the learning community, and we have organized learning in various fields such as machine learning, deep learning, data analysis, data mining, web crawling, programming, statistics, MySQL, and data competitions. You can join us by searching for the Datawhale Official Account on WeChat.


## Citation

If you use the content, code, or figures from this book in your articles, slides, courses, or projects, please attribute the source under CC BY-NC-SA 4.0, for example:

> Source: Ruyi Luo and Bo Kang, *Deep Recommendation Algorithms in Practice: From Cascade Architecture to Generative Paradigm*, https://datawhalechina.github.io/fun-rec/ (CC BY-NC-SA 4.0).

For commercial use or republication, please contact the authors in advance for permission.

For academic papers or technical reports, you can cite this work using the following BibTeX entry:

```bibtex
@book{luo2026funrec,
  title  = {Deep Recommendation Algorithms in Practice: From Cascade Architecture to Generative Paradigm},
  author = {Luo, Ruyi and Kang, Bo},
  year   = {2026},
  url    = {https://datawhalechina.github.io/fun-rec/},
  note   = {Datawhale Open-Source Book}
}
```


## LICENSE
<a rel="license" href="http://creativecommons.org/licenses/by-nc-sa/4.0/"><img alt="Creative Commons License" style="border-width:0" src="https://img.shields.io/badge/license-CC%20BY--NC--SA%204.0-lightgrey" /></a>
This work is licensed under a <a rel="license" href="http://creativecommons.org/licenses/by-nc-sa/4.0/">Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International License (CC BY-NC-SA 4.0)</a>.
