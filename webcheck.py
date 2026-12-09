# -*- coding: utf-8 -*-
"""联网查重：把论文片段送到公开网页检索，比对网络已有内容的重合度。

设计说明
--------
本模块在原有「离线近似查重」之外，增加一层**联网比对**：
把正文按句切分，抽取长度适中的连续片段（10–18 个保留字符），
逐条到公开搜索引擎检索，解析结果标题 / 摘要 / 链接，
与原文片段做规范化相似度比对，给出网络重合度估算。

边界与局限
~~~~~~~~~~
1. 公开搜索引擎只覆盖可公开访问的网页，**不含知网、维普、Turnitin、
   学位论文库等付费/内部数据库**，因此联网结果仍不等同正式查重报告。
2. 检索结果解析依赖页面结构，搜索引擎改版或反爬升级可能导致命中率下降。
3. 网络重合度为估算值，命中通用套话、新闻、百科内容属正常现象，
   最终是否构成重复需结合上下文与引用规范判断。
4. 纯标准库实现（urllib / re / html），不依赖 requests。
"""

import html as _html
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, asdict

try:
    import jieba
    jieba.setLogLevel(60)
    _HAS_JIEBA = True
except ImportError:
    _HAS_JIEBA = False

# ---------- 可调参数 ----------
# 单个片段参与检索 / 比对的保留字符长度区间（短语更利于检索命中）
SNIPPET_MIN = 10
SNIPPET_MAX = 18
# 最多送检多少个片段（避免一次查重请求过多、触发限流）
MAX_SNIPPETS = 12
# 检索结果候选条数（每个片段取前 N 条标题/摘要参与比对）
TOP_N = 5
# 相似度达到该阈值即判定为「网络重合」
SIM_THRESHOLD = 0.34
# 单次 HTTP 超时（秒）
TIMEOUT = 15
# 片段之间的间隔（秒），避免请求过快
REQUEST_INTERVAL = 0.5
# 检索源（搜狗对中文短语返回真实网页标题与摘要）
ENGINES = (
    "https://www.sogou.com/web?query={q}",
)

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def _is_keep(ch):
    return ("\u4e00" <= ch <= "\u9fff") or ("a" <= ch <= "z") or \
           ("A" <= ch <= "Z") or ("0" <= ch <= "9")


def _normalize(text):
    """仅保留汉字 / 字母 / 数字，字母转小写，便于比对。"""
    if not text:
        return ""
    return "".join(
        ch.lower() if "A" <= ch <= "Z" else ch
        for ch in text if _is_keep(ch)
    )


def _strip_tags(s):
    s = re.sub(r"<script[\s\S]*?</script>", " ", s, flags=re.I)
    s = re.sub(r"<style[\s\S]*?</style>", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return _html.unescape(re.sub(r"\s+", " ", s)).strip()


def _split_sentences(text):
    """把正文切成句子，返回保留原文位置信息的片段列表。"""
    parts = re.split(r"(?<=[。！？；\n!?;])", text)
    sentences = []
    cursor = 0
    for raw in parts:
        seg = raw.strip()
        if not seg:
            continue
        start = text.find(seg, cursor)
        if start < 0:
            start = cursor
        end = start + len(seg)
        sentences.append({"text": seg, "start": start, "end": end})
        cursor = end
    return sentences


# 停用词 / 虚词，不参与构造检索短语
_STOP = {
    "的", "了", "在", "是", "和", "与", "及", "或", "而", "但", "也", "都", "就",
    "对", "把", "被", "为", "从", "向", "于", "以", "其", "之", "等", "中", "上",
    "下", "这", "那", "一个", "一种", "通过", "进行", "对于", "关于", "以及",
}


def _snippet_of(sentence):
    """构造一个紧凑、有信息量的检索短语（4–8 个实词）。

    有 jieba 时按分词挑实词；否则回退到句首前若干保留字。
    短语用于检索，相似度比对仍基于规范化后的整句片段。
    """
    norm = _normalize(sentence)
    if len(norm) <= SNIPPET_MAX:
        return norm
    if _HAS_JIEBA:
        words = [w.strip() for w in jieba.cut(sentence) if w.strip()]
        keep = [w for w in words if _normalize(w) and w not in _STOP]
        # 优先保留 2 字及以上的实词，凑到 4–8 个
        long_words = [w for w in keep if len(w) >= 2]
        short_words = [w for w in keep if len(w) == 1]
        picked = long_words[:6] + short_words[:2]
        if len(picked) >= 2:
            return _normalize("".join(picked))
    return norm[:SNIPPET_MAX]


def _lcs_ratio(a, b):
    """最长公共子串长度占较短串的比例，0~1（适合中文短语比对）。"""
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    best = 0
    prev = [0] * (len(b) + 1)
    for i, ca in enumerate(a, 1):
        cur = [0] * (len(b) + 1)
        for j, cb in enumerate(b, 1):
            if ca == cb:
                cur[j] = prev[j - 1] + 1
                best = max(best, cur[j])
        prev = cur
    return best / len(a)


def _jaccard(a, b):
    """基于字符集合的 Jaccard 相似度，0~1。"""
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    return len(sa & sb) / len(sa | sb)


def _similarity(a, b):
    """组合相似度：公共子串占比与字符重合取加权平均。"""
    if not a or not b:
        return 0.0
    return round(0.6 * _lcs_ratio(a, b) + 0.4 * _jaccard(a, b), 3)


def _parse_sogou(html_text):
    """解析搜狗结果页，返回 [(title, snippet, url), ...]。"""
    results = []
    blocks = re.findall(r'<h3 class="vr-title[\s\S]*?</h3>([\s\S]*?)(?=<h3 class="vr-title|$)', html_text)
    heads = re.findall(r'<h3 class="vr-title[\s\S]*?</h3>', html_text)
    for i, head in enumerate(heads):
        hm = re.search(r'<a[^>]*href="([^"]+)"[^>]*>([\s\S]*?)</a>', head)
        if not hm:
            continue
        url = hm.group(1)
        title = _strip_tags(hm.group(2))
        body = blocks[i] if i < len(blocks) else ""
        sm = re.search(r'<div class="fz-mid space-txt"[\s\S]*?</div>', body)
        snippet = _strip_tags(sm.group(0)) if sm else ""
        if url.startswith("/"):
            url = "https://www.sogou.com" + url
        results.append((title, snippet, url))
    return results


def _fetch(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9"},
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        try:
            return raw.decode(charset, errors="replace")
        except LookupError:
            return raw.decode("utf-8", errors="replace")


@dataclass
class WebHit:
    snippet: str          # 送检的原文片段
    line: int             # 所在行号
    title: str            # 命中网页标题
    snippet_ref: str      # 命中网页摘要
    url: str              # 命中链接
    similarity: float     # 相似度 0~1
    match_chars: int      # 片段内保留字符数

    def as_dict(self):
        return asdict(self)


@dataclass
class WebResult:
    rate: float           # 网络重合度（片段占比 × 100）
    hit_snippets: int     # 命中片段数
    total_snippets: int   # 送检片段数
    hits: list
    online: bool = True   # 是否联网成功
    note: str = ""

    def as_dict(self):
        return asdict(self)


NOTE = (
    "联网比对仅检索公开网页，不含知网/维普/Turnitin 等付费或内部数据库；"
    "结果为网络重合度估算，不等同正式查重报告，需结合上下文判断。"
)


def _line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def check_web(text, max_snippets=MAX_SNIPPETS, do_fetch=True):
    """对正文做联网查重，返回 WebResult。

    do_fetch=False 时只做切分与占位计算，不发起网络请求（离线兜底）。
    """
    sentences = _split_sentences(text)
    snippets = []
    for s in sentences:
        sn = _snippet_of(s["text"])
        if len(sn) >= SNIPPET_MIN:
            snippets.append({"text": sn, "start": s["start"], "end": s["end"]})
    snippets = snippets[:max_snippets]

    hits = []
    online = True
    if not do_fetch:
        online = False
    else:
        import time
        for item in snippets:
            q = urllib.parse.quote(item["text"])
            body = ""
            for engine in ENGINES:
                url = engine.format(q=q)
                try:
                    body = _fetch(url)
                    break
                except Exception:
                    continue
            if not body:
                continue
            results = _parse_sogou(body)
            best = None
            for title, snippet_ref, link in results[:TOP_N]:
                ref_norm = _normalize(title + " " + snippet_ref)
                sim = _similarity(item["text"], ref_norm)
                if best is None or sim > best["similarity"]:
                    best = {"title": title, "snippet_ref": snippet_ref,
                            "url": link, "similarity": sim}
            if best and best["similarity"] >= SIM_THRESHOLD:
                hits.append(WebHit(
                    snippet=item["text"],
                    line=_line_of(text, item["start"]),
                    title=best["title"],
                    snippet_ref=best["snippet_ref"],
                    url=best["url"],
                    similarity=best["similarity"],
                    match_chars=len(item["text"]),
                ))
            time.sleep(REQUEST_INTERVAL)

    total = len(snippets)
    hit_n = len(hits)
    rate = round((hit_n / total) * 100, 1) if total else 0.0
    return WebResult(
        rate=rate,
        hit_snippets=hit_n,
        total_snippets=total,
        hits=hits,
        online=online,
        note=NOTE,
    )


def summary_lines(web):
    """联网查重摘要行，供报告复用。"""
    state = "联网" if web.online else "离线兜底（未联网）"
    return [
        "网络重合度（{0}）：{1}%  命中片段 {2}/{3}".format(
            state, web.rate, web.hit_snippets, web.total_snippets
        ),
        "说明：{0}".format(web.note),
    ]
