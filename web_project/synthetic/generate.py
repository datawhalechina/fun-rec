"""生成 FunRec 虚构片库：用户、评分，以及空的人物表；电影取自 catalog.jsonl。

产出与原预处理数据同表结构的 4 个 pickle（users / movies / ratings / movie_metadata），
以及数据集设定 dataset.json，离线流水线、入库脚本和在线服务把数据目录指过来即可运行。生成器不读取任何真实数据集：
电影的类型、年份、片长、片名和简介来自随代码发布的 catalog.jsonl（由 catalog.py 生成），
用户和评分的参数都写在本文件和 concepts.py 里，固定随机种子，结果逐字节可复现。

用法（在 web_project/backend 下，借用后端的 Python 环境）：

    uv run python ../synthetic/generate.py --out <输出目录>                    # 标准版
    uv run python ../synthetic/generate.py --out <输出目录> --preset quick     # 快速版
"""
import argparse
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from concepts import (AGES, AGE_WEIGHTS, ARCH_BY_AGE, ARCH_BY_GENDER, ARCH_BY_OCC, ARCHETYPES, BLOCKLIST, GENRES,
                      OCCUPATIONS)

HERE = Path(__file__).parent
CATALOG = HERE / 'catalog.jsonl'

# 数据集设定：在线服务、前端和入库脚本据此适配这份数据（见 backend/app/dataset.py）
DATASET_PROFILE = {
    'genres': GENRES,
    'home_rows': [{'genre': g, 'title': g + '片'} for g in ('动作', '喜剧', '剧情', '科幻')],
    'test_user': {'preferred_genres': ['科幻'], 'occupation': '工程师'},
    'imdb': False,
    'search_analyzer': 'cjk',
}

PRESETS = {
    'standard': dict(users=6000, movies=3000, ratings=600_000),
    'quick': dict(users=600, movies=300, ratings=30_000),
}

DIM = 32                      # 内容向量与兴趣向量的维数
TZ = timezone(timedelta(hours=8))
T0 = datetime(2023, 1, 1, tzinfo=TZ).timestamp()   # 评分时间范围
T1 = datetime(2025, 1, 1, tzinfo=TZ).timestamp()
DAY = 86400
N_REGIONS = 40
POP_DECAY = 0.7               # 活跃期末追热门的权重降到开始时的 30%


def unit(x, axis=-1):
    return x / np.linalg.norm(x, axis=axis, keepdims=True)


def pick(rng, items, weights=None):
    if weights is None:
        return items[rng.integers(len(items))]
    p = np.asarray(weights, dtype=float)
    return items[rng.choice(len(items), p=p / p.sum())]


# ---------- 电影 ----------

def load_movies(n):
    rows = [json.loads(l) for l in CATALOG.read_text(encoding='utf-8').splitlines()]
    rows = sorted(rows, key=lambda d: d['movie_id'])[:n]
    if len(rows) < n or not all(d.get('reviewed') for d in rows):
        raise SystemExit(f'{CATALOG.name} 不完整：需要前 {n} 部都已生成并通过复筛')
    rel = [datetime.combine(date.fromisoformat(d['release']), datetime.min.time(), TZ).timestamp() for d in rows]
    return dict(ids=[d['movie_id'] for d in rows], genres=[d['genres'] for d in rows], year=np.array([d['year'] for d in rows]), release=np.array(rel),
                runtime=np.array([d['runtime'] for d in rows]), title=[d['title'] for d in rows],
                text=[d['synopsis'] for d in rows])


# ---------- 用户 ----------

def make_users(rng, n):
    gender = rng.choice(['M', 'F'], size=n)
    age = rng.choice(AGES, size=n, p=AGE_WEIGHTS)
    occ_names = list(OCCUPATIONS)
    occ = np.array([pick(rng, occ_names, [OCCUPATIONS[o][AGES.index(a)] for o in occ_names]) for a in age])
    rw = 1 / np.arange(1, N_REGIONS + 1) ** 0.6
    region = rng.choice(N_REGIONS, size=n, p=rw / rw.sum())
    return dict(gender=gender, age=age, occupation=occ, region=region)


def archetype_prior(g, a, o):
    names = list(ARCHETYPES)
    w = np.array([.8 if k == '大众热门' else 1.0 for k in names])
    for table, key in ((ARCH_BY_AGE, a), (ARCH_BY_OCC, o), (ARCH_BY_GENDER, g)):
        for k, m in table.get(key, {}).items():
            w[names.index(k)] *= m
    return w / w.sum()


# ---------- 评分 ----------

def generate(seed, n_users, n_movies, n_ratings):
    rng = np.random.default_rng(seed)
    M = load_movies(n_movies)
    U = make_users(rng, n_users)

    # 内容向量：类型中心向量加权（首类型 0.6），加噪声后归一化
    C = unit(rng.normal(size=(len(GENRES), DIM)))
    gidx = {g: i for i, g in enumerate(GENRES)}
    G = np.zeros((n_movies, len(GENRES)))
    for i, gs in enumerate(M['genres']):
        G[i, gidx[gs[0]]] = .6
        for s in gs[1:]:
            G[i, gidx[s]] = .4 / (len(gs) - 1)
    # 题材簇：同一首类型下每约 10 部片成一簇（同系列、同题材），簇内的片常被同一批人连着看
    prim = np.array([gidx[gs[0]] for gs in M['genres']])
    cluster = np.zeros(n_movies, dtype=int)
    nc = 0
    for gi in range(len(GENRES)):
        ids = np.flatnonzero(prim == gi)
        if not len(ids):
            continue
        rng.shuffle(ids)
        parts = np.array_split(ids, max(1, round(len(ids) / 10)))
        for j, part in enumerate(parts):
            cluster[part] = nc + j
        nc += len(parts)
    cl_genre = np.array([prim[np.flatnonzero(cluster == c)[0]] for c in range(nc)])
    K = unit(rng.normal(size=(nc, DIM)))
    V = unit(unit(G @ C) + .6 * K[cluster] + .3 * unit(rng.normal(size=(n_movies, DIM))))
    GH = (G > 0).astype(float)                                   # 类型多热编码，用于同类型连看
    quality = rng.normal(size=n_movies)
    logpop = 2.0 * rng.normal(size=n_movies) + .35 * quality + .025 * (M['year'] - 2007)
    era = (M['year'] - 2012) / 10
    # 约 18% 的冷门片很难被发现，与追热门的权重无关，构成长尾
    discover = np.where(rng.random(n_movies) < .18, -3.0, 0.0)

    # 兴趣原型向量
    anames = list(ARCHETYPES)
    A = np.zeros((len(anames), DIM))
    AW = np.full((len(anames), len(GENRES)), 1.0)               # 各原型对各类型的偏好权重
    for k, name in enumerate(anames):
        gw = ARCHETYPES[name]
        if gw:
            A[k] = unit(sum(w * C[gidx[g]] for g, w in gw.items()))
            AW[k] = 0.05
            for g, w in gw.items():
                AW[k, gidx[g]] = w
    region_off = .25 * unit(rng.normal(size=(N_REGIONS, DIM)))
    era_by_age = {'18-24': .4, '25-34': .2, '35-44': 0, '45-54': -.2, '55+': -.5}

    # 活跃度：20 + 对数正态，按目标总量缩放
    raw = rng.lognormal(np.log(50), 1.0, size=n_users)
    cap = min(1000, int(.6 * n_movies))
    scale = 1.0
    for _ in range(30):
        cnt = np.minimum(20 + np.floor(raw * scale), cap)
        scale *= (n_ratings - 20 * n_users) / max(cnt.sum() - 20 * n_users, 1)
    cnt = np.minimum(20 + np.floor(raw * scale), cap).astype(int)

    rows = []
    for u in range(n_users):
        g, a, o, r = U['gender'][u], U['age'][u], U['occupation'][u], U['region'][u]
        prior = archetype_prior(g, a, o)
        a1 = rng.choice(len(anames), p=prior)
        noise = .35 * unit(rng.normal(size=DIM))
        vec = A[a1].copy()
        if rng.random() < .45:
            p2 = prior.copy(); p2[a1] = 0
            vec = vec + .6 * A[rng.choice(len(anames), p=p2 / p2.sum())]
        # 偏爱的题材簇：从所属原型偏好的类型里抽 2～5 个
        pc = AW[a1][cl_genre]
        fav = rng.choice(nc, size=min(int(rng.integers(2, 6)), nc), replace=False, p=pc / pc.sum())
        favvec = .5 * K[fav].sum(0) / np.sqrt(len(fav))
        u_early = unit(vec + favvec + noise + region_off[r] + 1e-9)
        drift = rng.random() < .3
        if drift:
            p3 = prior.copy(); p3[a1] = 0
            u_late = unit(.6 * A[a1] + A[rng.choice(len(anames), p=p3 / p3.sum())] + favvec + noise + region_off[r] + 1e-9)
        else:
            u_late = u_early
        popular = anames[a1] == '大众热门'
        alpha = 1.15 if popular else float(np.clip(rng.normal(.75, .15), .3, 1.2))
        beta = 1.5 if popular else float(np.clip(rng.normal(3.2, .6), 1.5, 5))
        era_u = rng.normal(era_by_age[a], .4)
        bias, amp = rng.normal(0, .35), rng.uniform(.7, 1.3)

        n = cnt[u]
        start = rng.uniform(T0, T1 - 30 * DAY)
        dur = np.clip(rng.lognormal(np.log(120 * DAY), 1.0) * (n / 70) ** .3, 7 * DAY, T1 - start - DAY)
        switch = start + rng.uniform(.3, .7) * dur
        rated = np.zeros(n_movies, dtype=bool)
        k = 0
        while k < n:
            L = int(min(1 + rng.poisson(4), 15, n - k))
            t = rng.uniform(start, start + dur)
            lam = 1 / (1 + np.exp(-(t - switch) / (10 * DAY))) if drift else 0.0
            ut = unit((1 - lam) * u_early + lam * u_late)
            aff = V @ ut
            since = t - M['release']
            heat = np.where(since >= 0, np.log1p(4 * np.exp(-np.maximum(since, 0) / (30 * DAY))), 0)
            # 新用户先看热门，看得越久口味越个人化：追热门的权重随活跃进度递减
            alpha_t = alpha * (1 - POP_DECAY * (t - start) / dur)
            base = alpha_t * logpop + discover + beta * aff + .6 * era_u * era + heat
            avail = (since >= 0) & ~rated
            if not avail.any():
                break
            prev = None
            for _ in range(L):
                if prev is None:
                    logit = base
                else:      # 会话内连看：同簇的片加成最大，同类型次之
                    logit = base + 3.0 * (cluster == cluster[prev]) + .8 * (GH @ GH[prev] > 0)
                logit = np.where(avail, logit, -np.inf)
                p = np.exp(logit - logit.max()); p /= p.sum()
                i = rng.choice(n_movies, p=p)
                avail[i] = False       # 每部片每人只评一次
                rated[i] = True
                prev = i
                score = 3.54 + bias + .45 * quality[i] + amp * (1.6 * (aff[i] - .3) + rng.normal(0, .75))
                rows.append((u + 1, M['ids'][i], float(np.clip(np.rint(score), 1, 5)), int(t)))
                t += rng.uniform(120, 900)
                k += 1
                if not avail.any():
                    break
    return M, U, rows


# ---------- 输出 ----------

EMPTY_META = {
    'title_crew': {'tconst': object, 'directors': object, 'writers': object},
    'title_principals': {'tconst': object, 'ordering': 'int64', 'nconst': object, 'category': object, 'job': object,
                         'characters': object},
    'title_akas': {'tconst': object, 'ordering': 'int64', 'title': object, 'region': object, 'language': object,
                   'types': object, 'attributes': object, 'isOriginalTitle': 'int64'},
    'title_ratings': {'tconst': object, 'averageRating': 'float64', 'numVotes': 'int64'},
    'name_basics': {'nconst': object, 'primaryName': object, 'birthYear': object, 'deathYear': object,
                    'primaryProfession': object, 'knownForTitles': object},
}


def to_frames(M, U, rows):
    n_users = len(U['gender'])
    movies = pd.DataFrame({
        'movie_id': [str(i) for i in M['ids']],     # 编号取自 catalog.jsonl，与海报文件名一致
        'title': M['title'],
        'genres': ['|'.join(g) for g in M['genres']],
        'description': M['text'],
        'imdb_id': [f'fr{i:07d}' for i in M['ids']],
        'titleType': 'movie',
        'primaryTitle': M['title'],
        'originalTitle': M['title'],
        'isAdult': 0.0,
        'startYear': [str(y) for y in M['year']],
        'endYear': '\\N',
        'runtimeMinutes': [str(r) for r in M['runtime']],
        'averageRating': np.nan,
        'numVotes': np.nan,
    })
    users = pd.DataFrame({
        'user_id': [str(i + 1) for i in range(n_users)],
        'gender': U['gender'],
        'age': U['age'],
        'occupation': U['occupation'],
        'zip_code': [f'R{r + 1:03d}' for r in U['region']],
    })
    r = pd.DataFrame(rows, columns=['user_id', 'movie_id', 'rating', 'timestamp'])
    r = r.sort_values(['user_id', 'timestamp', 'movie_id'], kind='stable').reset_index(drop=True)
    # 与原数据一致：1～5 星存为 2、4、6、8、10 分（10 分制，前端 10 颗星、在线服务的平均分门槛都按此设定）
    ratings = pd.DataFrame({'user_id': r['user_id'].astype(str), 'movie_id': r['movie_id'].astype(str),
                            'rating': (2 * r['rating']).astype(float), 'timestamp': r['timestamp'].astype(str)})
    meta = {k: pd.DataFrame({c: pd.Series(dtype=t) for c, t in cols.items()}) for k, cols in EMPTY_META.items()}
    return users, movies, ratings, meta


def stats(users, movies, ratings):
    per_user = ratings.groupby('user_id').size()
    per_movie = ratings.groupby('movie_id').size().reindex(movies['movie_id'], fill_value=0).sort_values(ascending=False)
    top1 = per_movie.iloc[:max(1, len(per_movie) // 100)].sum() / len(ratings)
    ustd = ratings.groupby('user_id')['rating'].std()
    prim = movies['genres'].str.split('|').str[0].value_counts(normalize=True)
    ts = ratings['timestamp'].astype(int)
    texts = pd.concat([movies['title'], movies['description']])
    blocked = sorted({m.group(0) for w in BLOCKLIST for s in texts for m in [re.search(w, s)] if m})
    return {
        'users': len(users), 'movies': len(movies), 'ratings': len(ratings),
        'per_user': {'mean': round(per_user.mean(), 1), 'median': float(per_user.median()), 'min': int(per_user.min()),
                     'max': int(per_user.max())},
        'top1pct_share': round(float(top1), 3),
        'movies_lt10': round(float((per_movie < 10).mean()), 3),
        'movies_zero': int((per_movie == 0).sum()),
        'rating_dist': {str(int(k)): round(float(v), 3) for k, v in ratings['rating'].value_counts(normalize=True).sort_index().items()},
        'rating_mean': round(float(ratings['rating'].mean()), 2),
        'users_flat': int((ustd.fillna(0) == 0).sum()),
        'ts_digits': sorted(set(ratings['timestamp'].str.len())),
        'ts_range': [datetime.fromtimestamp(int(ts.min()), TZ).isoformat(), datetime.fromtimestamp(int(ts.max()), TZ).isoformat()],
        'primary_genre_share': {k: round(float(v), 3) for k, v in prim.items()},
        'n_genres_dist': {str(k): round(float(v), 3) for k, v in movies['genres'].str.count(r'\|').add(1).value_counts(normalize=True).sort_index().items()},
        'title_len': {str(k): int(v) for k, v in movies['title'].str.len().value_counts().sort_index().items()},
        'desc_len': {'min': int(movies['description'].str.len().min()), 'max': int(movies['description'].str.len().max())},
        'blocklist_hits': blocked,
    }


def main():
    ap = argparse.ArgumentParser(description='生成 FunRec 虚构片库')
    ap.add_argument('--out', required=True, help='输出目录')
    ap.add_argument('--preset', choices=list(PRESETS), default='standard')
    ap.add_argument('--seed', type=int, default=20261009)
    args = ap.parse_args()

    cfg = PRESETS[args.preset]
    M, U, rows = generate(args.seed, cfg['users'], cfg['movies'], cfg['ratings'])
    users, movies, ratings, meta = to_frames(M, U, rows)

    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    users.to_pickle(out / 'users.pkl')
    movies.to_pickle(out / 'movies.pkl')
    ratings.to_pickle(out / 'ratings.pkl')
    pd.to_pickle(meta, out / 'movie_metadata.pkl')
    name = 'funrec-movies-synthetic' + ('' if args.preset == 'standard' else '-' + args.preset)
    profile = {'name': name, **DATASET_PROFILE}
    (out / 'dataset.json').write_text(json.dumps(profile, ensure_ascii=False, indent=1), encoding='utf-8')
    st = stats(users, movies, ratings)
    (out / 'stats.json').write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding='utf-8')
    write_readme(out, name, st)
    print(json.dumps(st, ensure_ascii=False, indent=1))


def write_readme(out, name, st):
    """数据目录随附的说明（编辑 2026-10-19 要求数据包里写明数据纯属虚构）。"""
    text = f"""FunRec 虚构片库（{name}）

相关数据纯属虚构，仅用于演示案例实践，如有雷同，纯属巧合。
片名、简介、海报、用户和评分均为程序合成，与任何真实的作品、人物和用户无关，不包含演职员信息。

规模：{st['users']} 名用户、{st['movies']} 部电影、{st['ratings']} 条评分。
生成方式与各文件的说明见 web_project/synthetic/README.md。
使用时把 web_project/.env（由 .env.example 复制）中的 FUNREC_RAW_DATA_PATH 设为本目录的绝对路径。
"""
    (out / 'README.txt').write_text(text, encoding='utf-8')


if __name__ == '__main__':
    main()
