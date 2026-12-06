"""生成片库目录 catalog.jsonl（维护者用）：每部电影的类型、年份、上映日、片长、片名和简介。

1. 骨架：类型、年份、上映日、片长和构思种子（场景、身份、物件）用固定随机种子抽取；
2. 撰写：按批交给大模型写片名和简介，逐条校验（格式、长度、禁用词、全库去重、
   与真实影视作品重名），不合格的带上原因退回重写；
3. 复筛：全部写完后再请模型按合规要求逐批审一遍，被指出的条目退回重写，再审。

产物 catalog.jsonl 随代码发布，generate.py 只读它，读者复现数据不需要调用模型。
可以断点续跑：已通过的条目会保留。

用法（需要本机装有 Claude Code 命令行）：
    python3 catalog.py --real-titles <真实片名表，每行一个> [--n 3000] [--model claude-haiku-5-5] [--jobs 6]
"""
import argparse
import json
import os
import random
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

from concepts import BLOCKLIST, CO_GENRES, GENRES, PRIMARY_WEIGHTS, RUNTIME, SEEDS

HERE = Path(__file__).parent
OUT = HERE / 'catalog.jsonl'
YEARS = range(1990, 2025)

SYSTEM = '你是电影资料库的编辑，为一个教学用的虚构片库撰写中文片名和简介。严格按要求只输出 JSON。'

RULES = '''要求：
1. 片名：中文，2～7 个字，原创，不要用任何已有影视作品、小说或歌曲的名字；不带书名号、标点、数字和外文。
2. 简介：中文，60～110 字，2～3 句；交代人物、处境和看点，不剧透结局；人物只写身份（如「一位退休的语文老师」），不起姓名，也不用「老王」「小李」这类称呼。
3. 与给定的类型和上映年份相符：2000 年以前的片不出现手机、互联网、网店、快递、监控录像；2015 年以前的片不出现直播、主播、网红、短视频、外卖骑手、微信群、网购、智能手机。「构思种子」只是灵感，可以只用其中一部分，也可以改写；与年份冲突时以年份为准。片名和简介要彼此呼应。
4. 不写：真实的国家、省市、地名、机构、品牌、人物；历史朝代、帝王、科举、历史事件；政治、宗教、民族；拆迁、下岗、留守儿童等社会议题；鬼怪、神佛、灵异、算命等迷信、穿越；战争与军队；枪械、爆炸、绑架、血腥、死亡、自杀；色情、毒品、赌博；未成年人遇险的细节；歧视与低俗。不用阿拉伯数字。
5. 分类型的注意：犯罪片落在侦破上，不渲染作案手法；历史片写手艺传承和旧时市井生活；科幻片不写战争和外星入侵；动画片面向儿童，温和明亮。
6. 片名风格要多样：不要都用「X之Y」「X的Y」同一种句式，同一批里不要重复用词。'''

REVIEW = '''下面是一个教学用虚构片库里的电影（编号、类型、年份、片名、简介）。请逐条审查，只列出有下列问题的条目：
1. 出现真实的国家、省市、地名、机构、品牌或真实人物；
2. 涉及历史朝代、帝王、科举、历史事件，或政治、宗教、民族话题，或拆迁、下岗、留守儿童等社会议题；
3. 鬼怪、神佛、灵异、迷信、穿越；战争与军队；
4. 血腥暴力、死亡、自杀、枪械细节、色情、毒品、赌博；未成年人遇险的细节；歧视或低俗；
5. 给人物起了具体姓名（含「老王」「小李」这类称呼）；
6. 内容与上映年份明显不符（2000 年以前出现手机、互联网、网店、快递、监控录像；2015 年以前出现直播、网红、短视频、外卖骑手、微信群、网购、智能手机）；
7. 片名与简介明显对不上，或片名就是广为人知的已有作品名。
只输出 JSON 数组，如 [{"id": 12, "reason": "……"}]；没有问题就输出 []。'''


# ---------- 骨架 ----------

def pick(r, items, weights=None):
    return r.choices(items, weights=weights)[0] if weights else r.choice(items)


def skeleton(n, seed):
    r = random.Random(seed)
    rows = []
    yw = [1.0725 ** (y - 1990) for y in YEARS]
    for i in range(1, n + 1):
        g = pick(r, GENRES, [PRIMARY_WEIGHTS[x] for x in GENRES])
        gs = [g]
        k = pick(r, [1, 2, 3], [.45, .40, .15])
        co = dict(CO_GENRES[g])
        while len(gs) < k and co:
            s = pick(r, list(co), list(co.values()))
            gs.append(s)
            co.pop(s)
        y = pick(r, list(YEARS), yw)
        rel = date(y, 1, 1) + timedelta(days=r.randrange(365))
        mu, sd = RUNTIME[g]
        rt = int(min(180, max(70, r.gauss(mu, sd))))
        src = pick(r, SEEDS[g]['bundles']) if 'bundles' in SEEDS[g] else SEEDS[g]
        seed_ = dict(place=pick(r, src['places']), role=pick(r, src['roles']), thing=pick(r, src['things']))
        rows.append(dict(movie_id=i, genres=gs, year=y, release=rel.isoformat(), runtime=rt, seed=seed_))
    return rows


# ---------- 调用模型 ----------

def call(prompt, model, workdir):
    env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}
    cmd = ['claude', '-p', prompt, '--model', model, '--tools', '', '--strict-mcp-config',
           '--system-prompt', SYSTEM, '--output-format', 'json', '--effort', 'low']
    p = subprocess.run(cmd, cwd=workdir, env=env, capture_output=True, text=True, timeout=900,
                       stdin=subprocess.DEVNULL)
    d = json.loads(p.stdout)
    text = d.get('result', '')
    m = re.search(r'\[.*\]', text, re.S)
    if not m:
        raise ValueError(f'模型没有返回 JSON 数组：{text[:200]}')
    return json.loads(m.group(0)), d.get('total_cost_usd', 0.0)


def write_prompt(items):
    lines = []
    for it in items:
        s = it['seed']
        line = (f'id={it["movie_id"]} | 类型：{"/".join(it["genres"])} | 年份：{it["year"]} | '
                f'构思种子：场景「{s["place"]}」、身份「{s["role"]}」、物件「{s["thing"]}」')
        if it.get('retry'):
            line += f' | 注意：{it["retry"]}'
        lines.append(line)
    return ('为下面每部虚构电影写一个片名和一段简介。\n\n' + RULES + '\n\n输入（每行一部）：\n' + '\n'.join(lines)
            + '\n\n输出：JSON 数组，每个元素 {"id": 编号, "title": "片名", "synopsis": "简介"}，顺序与输入一致，'
              '不要输出其他内容。')


def review_prompt(items):
    lines = [f'{it["movie_id"]} | {"/".join(it["genres"])} | {it["year"]} | {it["title"]} | {it["synopsis"]}'
             for it in items]
    return REVIEW + '\n\n' + '\n'.join(lines)


# ---------- 校验 ----------

TITLE_RE = re.compile(r'^[一-鿿]{2,7}$')


def check(title, synopsis, taken, real):
    if not TITLE_RE.match(title or ''):
        return f'片名「{title}」不合格式（只用 2～7 个汉字）'
    if title in taken:
        return f'片名「{title}」与库内其他电影重复'
    if title in real:
        return f'片名「{title}」与已有影视作品重名'
    if not 55 <= len(synopsis or '') <= 130:
        return f'简介长度 {len(synopsis or "")} 字，应为 60～110 字'
    if re.search(r'[A-Za-z]', synopsis):
        return '简介里不要出现外文字母'
    if re.search(r'[0-9０-９]', synopsis):
        return '简介里不要用阿拉伯数字'
    hit = [m.group(0) for w in BLOCKLIST for m in [re.search(w, title + synopsis)] if m]
    if hit:
        return f'出现了不该写的词：{"、".join(hit)}'
    return None


# ---------- 主流程 ----------

def load():
    if not OUT.exists():
        return {}
    return {d['movie_id']: d for d in map(json.loads, OUT.read_text(encoding='utf-8').splitlines())}


def save(rows):
    tmp = OUT.with_suffix('.tmp')
    tmp.write_text(''.join(json.dumps(rows[k], ensure_ascii=False) + '\n' for k in sorted(rows)), encoding='utf-8')
    tmp.replace(OUT)


def run_batches(batches, fn, jobs):
    with ThreadPoolExecutor(jobs) as ex:
        futs = {ex.submit(fn, b): b for b in batches}
        for f in as_completed(futs):
            try:
                yield futs[f], f.result(), None
            except Exception as e:     # 单批失败不影响其他批，下一轮重试
                yield futs[f], None, e


def write_pass(rows, pending, real, model, jobs, workdir, batch=40):
    taken = {d['title'] for d in rows.values() if d.get('title')}
    cost = 0.0
    items = [rows[i] for i in sorted(pending)]
    batches = [items[k:k + batch] for k in range(0, len(items), batch)]
    rejected = 0
    for b, res, err in run_batches(batches, lambda b: call(write_prompt(b), model, workdir), jobs):
        if err:
            print(f'  批次失败（{len(b)} 条，下一轮重试）：{err}')
            continue
        out, c = res
        cost += c
        got = {o.get('id'): o for o in out if isinstance(o, dict)}
        for it in b:
            o = got.get(it['movie_id'], {})
            title, syn = (o.get('title') or '').strip(), (o.get('synopsis') or '').strip()
            why = check(title, syn, taken, real)
            if why:
                it['retry'] = why
                rejected += 1
                continue
            it.update(title=title, synopsis=syn)
            it.pop('retry', None)
            taken.add(title)
            pending.discard(it['movie_id'])
        save(rows)
    print(f'  本轮退回 {rejected} 条，剩余 {len(pending)} 条未完成，花费约 ${cost:.2f}')
    return cost


def review_pass(rows, ids, model, jobs, workdir, batch=60):
    items = [rows[i] for i in sorted(ids)]
    batches = [items[k:k + batch] for k in range(0, len(items), batch)]
    flagged, cost, failed = {}, 0.0, set()
    for b, res, err in run_batches(batches, lambda b: call(review_prompt(b), model, workdir), jobs):
        if err:
            failed |= {it['movie_id'] for it in b}
            continue
        out, c = res
        cost += c
        for o in out:
            if isinstance(o, dict) and o.get('id') in rows:
                flagged[o['id']] = str(o.get('reason', ''))
    return flagged, failed, cost


def main():
    global OUT
    ap = argparse.ArgumentParser(description='生成片库目录 catalog.jsonl')
    ap.add_argument('--n', type=int, default=3000)
    ap.add_argument('--seed', type=int, default=20261009)
    ap.add_argument('--real-titles', required=True, help='真实片名表（每行一个），用于查重名')
    ap.add_argument('--model', default='claude-haiku-5-5')
    ap.add_argument('--jobs', type=int, default=6)
    ap.add_argument('--rounds', type=int, default=6)
    ap.add_argument('--out', default=str(OUT), help='输出文件（试跑时可指到别处）')
    ap.add_argument('--redo', help='JSON 文件 {编号: [原因, …]}：这些条目按原因退回重写（如复查发现的年份错位）')
    args = ap.parse_args()
    OUT = Path(args.out)

    real = set(Path(args.real_titles).read_text(encoding='utf-8').split('\n')) - {''}
    rows = load()
    for sk in skeleton(args.n, args.seed):
        old = rows.get(sk['movie_id'])
        if not old or old.get('seed') != sk['seed'] or old.get('genres') != sk['genres']:
            rows[sk['movie_id']] = sk
    if args.redo:
        for k, why in json.loads(Path(args.redo).read_text(encoding='utf-8')).items():
            d = rows[int(k)]
            if d.get('title'):
                d['retry'] = f'上一版「{d["title"]}」需要重写：{"；".join(why)}'
            for f in ('title', 'synopsis', 'reviewed'):
                d.pop(f, None)
    save(rows)
    workdir = tempfile.mkdtemp(prefix='funrec-catalog-')
    total = 0.0
    reviewed = {i for i, d in rows.items() if d.get('reviewed')}
    for rnd in range(1, args.rounds + 1):
        pending = {i for i, d in rows.items() if not d.get('title')}
        if pending:
            print(f'第 {rnd} 轮撰写：{len(pending)} 条')
            total += write_pass(rows, pending, real, args.model, args.jobs, workdir)
        todo = {i for i, d in rows.items() if d.get('title') and i not in reviewed}
        if not todo:
            if not pending:
                break
            continue
        print(f'第 {rnd} 轮复筛：{len(todo)} 条')
        flagged, failed, c = review_pass(rows, todo, args.model, args.jobs, workdir)
        total += c
        for i in todo - failed:
            if i in flagged:
                d = rows[i]
                d['retry'] = f'上一版「{d["title"]}」被退回：{flagged[i]}'
                d.pop('title', None)
                d.pop('synopsis', None)
            else:
                rows[i]['reviewed'] = True
                reviewed.add(i)
        save(rows)
        print(f'  复筛退回 {len(todo & set(flagged))} 条')
    left = [i for i, d in rows.items() if not d.get('reviewed')]
    print(f'完成：{len(rows) - len(left)} / {len(rows)} 条通过，累计花费约 ${total:.2f}')
    if left:
        print('未完成的编号：', left[:50])


if __name__ == '__main__':
    main()
