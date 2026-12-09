/* 论文 AI 味检测内核 — Android 版（与 Python 版 analyzer.py / fixes.py 逻辑一致） */
(function (global) {
  'use strict';

  var RULES_DATA = null;   // {rules, categoryOrder, levelLabel}
  var REPL_DATA = null;    // {safe, trailingPunct}
  var PLAG_DATA = null;    // {n, corpus, bands, note}

  /* ---- 评分口径：与 Python 版 analyzer.py v2.0 完全一致 ---- */
  var LEVEL_WEIGHT = { high: 3.0, medium: 1.5, low: 0.5 };
  var DENSITY_DECAY = 2.5;      // 分数 = 100 * exp(-每百字加权密度 / 2.5)
  var MIN_UNIT_CHARS = 300;     // 不足 300 字按 300 字计
  var DENSITY_RULE_LIMIT = { D01: 3.0 };  // 「可能」每百字允许 3 处

  /* ---- 结构指标：与 structure.py 一致 ---- */
  var ST = {
    MIN_CHARS: 150, MIN_SENTENCES: 6, MIN_PARAGRAPHS: 4,
    SENT_CV: 0.33, PARA_CV: 0.18, CONNECTOR: 0.40,
    NGRAM_N: 4, NGRAM_REPEAT: 0.10,
    PER_FLAG: 6.0, MAX: 18.0
  };
  var CONNECTORS = ['然而', '此外', '因此', '同时', '首先', '其次', '再次', '最后', '总之',
    '综上', '值得注意', '总的来说', '总体而言', '换言之', '另一方面', '由此可见', '可见',
    '进一步', '与此同时', '不仅如此', '更重要的是'];
  var QUOTE_CUES = ['写道', '指出', '认为', '提出', '称', '原文', '载于', '所述'];

  function init(rulesJson, replJson, plagJson) {
    RULES_DATA = typeof rulesJson === 'string' ? JSON.parse(rulesJson) : rulesJson;
    REPL_DATA = typeof replJson === 'string' ? JSON.parse(replJson) : replJson;
    if (plagJson) PLAG_DATA = typeof plagJson === 'string' ? JSON.parse(plagJson) : plagJson;
  }

  function lineOf(text, pos) {
    var n = 1;
    for (var i = 0; i < pos; i++) { if (text.charAt(i) === '\n') n++; }
    return n;
  }

  /* 不参与检测的区间：参考文献段、图表题注、[n] 文献条目、转引原文 */
  function maskedRanges(text) {
    var ranges = [];
    var reRef = /^[ \t]*(参考文献|References)[ \t]*[:：]?[ \t]*$/gmi;
    var m, last = null;
    while ((m = reRef.exec(text)) !== null) { last = m.index; }
    if (last !== null) ranges.push([last, text.length]);

    [/^[ \t]*(图|表|Figure|Table)[ \t]*\d+[^\n]*$/gmi,
     /^[ \t]*\[\d+\][^\n]*$/gm].forEach(function (re) {
      var h;
      while ((h = re.exec(text)) !== null) ranges.push([h.index, h.index + h[0].length]);
    });

    var reQ = /[“"][^”"]{6,}[”"]/g, q;
    while ((q = reQ.exec(text)) !== null) {
      var before = text.substring(Math.max(0, q.index - 40), q.index);
      for (var i = 0; i < QUOTE_CUES.length; i++) {
        if (before.indexOf(QUOTE_CUES[i]) >= 0) {
          ranges.push([q.index, q.index + q[0].length]);
          break;
        }
      }
    }

    ranges.sort(function (a, b) { return a[0] - b[0]; });
    var merged = [];
    ranges.forEach(function (r) {
      var prev = merged[merged.length - 1];
      if (prev && r[0] <= prev[1]) prev[1] = Math.max(prev[1], r[1]);
      else merged.push([r[0], r[1]]);
    });
    return merged;
  }

  function isMasked(pos, ranges) {
    for (var i = 0; i < ranges.length; i++) {
      if (pos < ranges[i][0]) return false;
      if (pos < ranges[i][1]) return true;
    }
    return false;
  }

  /* 同一段文字只算一个命中：起点靠前、等级高、更长的优先保留 */
  function dropOverlaps(findings) {
    var ordered = findings.slice().sort(function (a, b) {
      if (a.start !== b.start) return a.start - b.start;
      if (b.weight !== a.weight) return b.weight - a.weight;
      return (b.end - b.start) - (a.end - a.start);
    });
    var kept = [], lastEnd = -1;
    ordered.forEach(function (f) {
      if (f.start >= lastEnd) { kept.push(f); lastEnd = f.end; }
    });
    kept.sort(function (a, b) { return a.start - b.start || a.end - b.end; });
    return kept;
  }

  /* ---------- 结构指标 ---------- */
  function meanCv(values) {
    if (values.length < 2) return null;
    var mean = values.reduce(function (s, v) { return s + v; }, 0) / values.length;
    if (mean <= 0) return null;
    var va = values.reduce(function (s, v) { return s + (v - mean) * (v - mean); }, 0) / values.length;
    return Math.sqrt(va) / mean;
  }

  function splitSentences(text) {
    return text.split(/[。！？!?；;]+/).map(function (s) { return s.trim(); })
      .filter(function (s) { return s.length >= 4; });
  }

  function splitParagraphs(text) {
    var parts = text.split(/\n\s*\n/).map(function (p) { return p.trim(); })
      .filter(function (p) { return p.length >= 20; });
    if (parts.length >= 2) return parts;
    return text.split('\n').map(function (p) { return p.trim(); })
      .filter(function (p) { return p.length >= 20; });
  }

  function ngramRepeat(text) {
    var clean = text.replace(/[\s，。；：、！？（）()“”"'‘’—…·,.;:!?]/g, '');
    var n = ST.NGRAM_N;
    if (clean.length < n * 4) return null;
    var seen = {}, repeat = 0, total = 0;
    for (var i = 0; i + n <= clean.length; i++) {
      var g = clean.substring(i, i + n);
      total++;
      if (Object.prototype.hasOwnProperty.call(seen, g)) repeat++;
      else seen[g] = 1;
    }
    return total ? repeat / total : null;
  }

  function analyzeStructure(text) {
    var chars = text.replace(/\s/g, '').length;
    var res = { available: false, metrics: {}, counts: { sentences: 0, paragraphs: 0, chars: chars }, flags: [], penalty: 0 };
    if (chars < ST.MIN_CHARS) return res;

    var sentences = splitSentences(text);
    var paragraphs = splitParagraphs(text);
    var sentLens = sentences.map(function (s) { return s.length; });
    var paraLens = paragraphs.map(function (p) { return p.length; });

    var sentCv = sentences.length >= ST.MIN_SENTENCES ? meanCv(sentLens) : null;
    var paraCv = paragraphs.length >= ST.MIN_PARAGRAPHS ? meanCv(paraLens) : null;
    var repeat = ngramRepeat(text);
    var connHits = 0;
    sentences.forEach(function (s) {
      for (var i = 0; i < CONNECTORS.length; i++) {
        if (s.indexOf(CONNECTORS[i]) === 0) { connHits++; break; }
      }
    });
    var connRatio = sentences.length ? connHits / sentences.length : null;

    res.counts = { sentences: sentences.length, paragraphs: paragraphs.length, chars: chars };
    res.metrics = {
      sentence_cv: sentCv === null ? null : Math.round(sentCv * 1000) / 1000,
      paragraph_cv: paraCv === null ? null : Math.round(paraCv * 1000) / 1000,
      connector_ratio: connRatio === null ? null : Math.round(connRatio * 1000) / 1000,
      ngram_repeat: repeat === null ? null : Math.round(repeat * 1000) / 1000
    };
    res.available = sentCv !== null || connRatio !== null;

    if (sentCv !== null && sentCv < ST.SENT_CV) {
      res.flags.push('句长过于齐整：变异系数 ' + (Math.round(sentCv * 100) / 100) +
        '（低于 ' + ST.SENT_CV + '），句子读起来像同一长度切出来的');
    }
    if (paraCv !== null && paraCv < ST.PARA_CV) {
      res.flags.push('段落长短雷同：变异系数 ' + (Math.round(paraCv * 100) / 100) +
        '（低于 ' + ST.PARA_CV + '），段落像是等长排布');
    }
    if (connRatio !== null && connRatio > ST.CONNECTOR) {
      res.flags.push(Math.round(connRatio * 100) + '% 的句子以连接词开头（阈值 ' +
        Math.round(ST.CONNECTOR * 100) + '%），过渡词密度偏高');
    }
    if (repeat !== null && repeat > ST.NGRAM_REPEAT) {
      res.flags.push('4 字片段重复率 ' + (Math.round(repeat * 1000) / 10) + '%（阈值 ' +
        Math.round(ST.NGRAM_REPEAT * 100) + '%），句式自我复读明显');
    }

    if (res.flags.length >= 2) {
      res.penalty = Math.min(ST.MAX, ST.PER_FLAG * (res.flags.length - 1));
    }
    return res;
  }

  /* 扫描文本，返回 {findings, stats} */
  function analyze(text) {
    var masked = maskedRanges(text);
    var findings = [];
    RULES_DATA.rules.forEach(function (rule) {
      var re;
      try { re = new RegExp(rule.pattern, 'g'); } catch (e) { return; }
      var m;
      while ((m = re.exec(text)) !== null) {
        if (m[0].length === 0) { re.lastIndex++; continue; }
        if (isMasked(m.index, masked)) continue;
        findings.push({
          ruleId: rule.id,
          category: rule.category,
          level: rule.level,
          weight: LEVEL_WEIGHT[rule.level],
          text: m[0],
          start: m.index,
          end: m.index + m[0].length,
          line: lineOf(text, m.index),
          suggestion: rule.suggest,
          why: rule.why
        });
      }
    });
    findings.sort(function (a, b) { return a.start - b.start || a.end - b.end; });
    findings = dropOverlaps(findings);

    var order = RULES_DATA.categoryOrder;
    var stats = {
      total: 0,
      byCategory: {},
      byLevel: { high: 0, medium: 0, low: 0 },
      chars: text.trim().length,
      per1000: 0,
      per100: 0,
      weighted: 0,
      score: 100,
      grade: '',
      structure: null
    };
    order.forEach(function (c) { stats.byCategory[c] = 0; });

    // 密度触发型规则：全文密度未超限的整条不计分也不列出
    var chars = Math.max(stats.chars, 1);
    Object.keys(DENSITY_RULE_LIMIT).forEach(function (rid) {
      var hits = findings.filter(function (f) { return f.ruleId === rid; });
      if (hits.length && hits.length / (chars / 100) <= DENSITY_RULE_LIMIT[rid]) {
        findings = findings.filter(function (f) { return f.ruleId !== rid; });
      }
    });

    findings.forEach(function (f) {
      stats.byCategory[f.category] = (stats.byCategory[f.category] || 0) + 1;
      stats.byLevel[f.level]++;
    });
    stats.total = findings.length;
    if (stats.chars > 0) {
      stats.per1000 = Math.round(findings.length / stats.chars * 1000 * 100) / 100;
    }

    var weighted = findings.reduce(function (s, f) { return s + f.weight; }, 0);
    var unit = Math.max(stats.chars, MIN_UNIT_CHARS) / 100;
    stats.weighted = Math.round(weighted * 100) / 100;
    stats.per100 = Math.round(weighted / unit * 100) / 100;
    stats.score = Math.round(100 * Math.exp(-stats.per100 / DENSITY_DECAY) * 10) / 10;

    stats.structure = analyzeStructure(text);
    if (stats.structure.penalty) {
      stats.score = Math.round(Math.max(stats.score - stats.structure.penalty, 1) * 10) / 10;
    }

    var s = stats.score;
    if (s >= 80) stats.grade = '自然，AI 味很低';
    else if (s >= 60) stats.grade = '较自然，少量痕迹';
    else if (s >= 40) stats.grade = 'AI 味较明显';
    else if (s >= 20) stats.grade = 'AI 味明显，建议修改';
    else stats.grade = 'AI 味严重，需重点润色';
    return { findings: findings, stats: stats };
  }

  /* 为每条命中生成修改方案；可自动替换的返回 {start,end,new} */
  function buildPlan(f, text) {
    var safe = REPL_DATA.safe;
    var old = f.text;
    if (Object.prototype.hasOwnProperty.call(safe, old)) {
      var nv = safe[old];
      if (nv === '') {
        var de = f.end;
        var punct = REPL_DATA.trailingPunct;
        while (de < text.length && punct.indexOf(text.charAt(de)) >= 0) de++;
        return {
          planText: '自动修改：删去“' + old + '”。',
          replace: { start: f.start, end: de, text: '' }
        };
      }
      return {
        planText: '自动修改：将“' + old + '”改为“' + nv + '”。',
        replace: { start: f.start, end: f.end, text: nv }
      };
    }
    return { planText: '修改建议：' + f.suggestion, replace: null };
  }

  /* 应用所有安全替换，返回 {revised, changes}；
     change = {start,end,old,new,newStart,newEnd} */
  function applyReplacements(text, findings) {
    var applied = [];
    findings.forEach(function (f) {
      var p = buildPlan(f, text);
      if (p.replace) {
        applied.push({
          start: p.replace.start,
          end: p.replace.end,
          newText: p.replace.text,
          finding: f
        });
      }
    });
    applied.sort(function (a, b) { return a.start - b.start || (b.end - b.start) - (a.end - a.start); });
    var result = text;
    var offset = 0;
    var changes = [];
    applied.forEach(function (a) {
      var ns = a.start + offset;
      var ne = ns + a.newText.length;
      var oldText = text.substring(a.start, a.end);
      result = result.substring(0, ns) + a.newText + result.substring(ns + (a.end - a.start));
      offset += a.newText.length - (a.end - a.start);
      changes.push({
        start: a.start, end: a.end, old: oldText,
        new: a.newText, newStart: ns, newEnd: ne
      });
    });
    changes.sort(function (x, y) { return x.newStart - y.newStart; });
    return { revised: result, changes: changes };
  }

  /* ---------- 离线查重率（与 Python plagiarism.py 算法一致） ---------- */
  function isKeep(ch) {
    var c = ch.charCodeAt(0);
    return (c >= 0x4e00 && c <= 0x9fff) ||
           (c >= 97 && c <= 122) || (c >= 65 && c <= 90) ||
           (c >= 48 && c <= 57);
  }

  /* 规范化：返回 {clean, posmap} */
  function normalize(text) {
    var clean = '', posmap = [];
    for (var i = 0; i < text.length; i++) {
      var ch = text.charAt(i);
      if (!isKeep(ch)) continue;
      if (ch >= 'A' && ch <= 'Z') ch = ch.toLowerCase();
      clean += ch;
      posmap.push(i);
    }
    return { clean: clean, posmap: posmap };
  }

  function levelOf(rate) {
    var bands = (PLAG_DATA && PLAG_DATA.bands) || [[10, '低'], [25, '中']];
    for (var i = 0; i < bands.length; i++) {
      if (rate < bands[i][0]) return bands[i][1];
    }
    return '高';
  }

  /* 检测重复度，返回 {rate,dupChars,totalChars,bySource,segments,level,note} */
  function checkPlagiarism(text) {
    var n = (PLAG_DATA && PLAG_DATA.n) || 10;
    var corpus = (PLAG_DATA && PLAG_DATA.corpus) || [];
    var note = (PLAG_DATA && PLAG_DATA.note) || '';
    var norm = normalize(text);
    var clean = norm.clean, posmap = norm.posmap;
    var total = clean.length;
    if (total < n) {
      return { rate: 0, dupChars: 0, totalChars: total,
               bySource: { '公共语料': 0, '自我重复': 0 }, segments: [], level: '低', note: note };
    }

    // 语料 n-gram → 示例句
    var corpusExamples = {};
    corpus.forEach(function (sent) {
      var cc = normalize(sent).clean;
      for (var i = 0; i <= cc.length - n; i++) {
        var g = cc.substring(i, i + n);
        if (!Object.prototype.hasOwnProperty.call(corpusExamples, g)) corpusExamples[g] = sent;
      }
    });

    // 文本 n-gram 与计数
    var grams = [];
    for (var i = 0; i <= total - n; i++) grams.push(clean.substring(i, i + n));
    var counts = {};
    grams.forEach(function (g) { counts[g] = (counts[g] || 0) + 1; });

    var labels = new Array(total).fill(null);
    var examples = {};
    for (var i = 0; i < grams.length; i++) {
      var g = grams[i], lab, ex;
      if (Object.prototype.hasOwnProperty.call(corpusExamples, g)) {
        lab = '公共语料'; ex = corpusExamples[g];
      } else if (counts[g] > 1) {
        var first = -1;
        for (var j = 0; j <= i; j++) { if (grams[j] === g) { first = j; break; } }
        lab = '自我重复';
        ex = text.substring(posmap[first], posmap[first + n - 1] + 1);
      } else { continue; }
      for (var k = i; k < i + n; k++) { labels[k] = lab; examples[k] = ex; }
    }

    // 合并连续标记区间
    var segments = [];
    var k = 0;
    while (k < total) {
      if (labels[k] === null) { k++; continue; }
      var j = k, labs = {};
      while (j < total && labels[j] !== null) { labs[labels[j]] = 1; j++; }
      var start = posmap[k], end = posmap[j - 1] + 1;
      var labKeys = Object.keys(labs);
      var source = labKeys.length === 1 ? labKeys[0] : '混合重复';
      var ex = '';
      for (var t = k; t < j; t++) { if (t in examples) { ex = examples[t]; break; } }
      segments.push({
        start: start, end: end, text: text.substring(start, end),
        source: source, matched: ex,
        line: text.substring(0, start).split('\n').length
      });
      k = j;
    }

    var dupChars = labels.filter(function (x) { return x !== null; }).length;
    var rate = total ? Math.round(dupChars / total * 1000) / 10 : 0;
    var bySource = { '公共语料': 0, '自我重复': 0 };
    labels.forEach(function (x) { if (x in bySource) bySource[x]++; });
    return {
      rate: rate, dupChars: dupChars, totalChars: total,
      bySource: bySource, segments: segments, level: levelOf(rate), note: note
    };
  }

  global.PaperAIEngine = {
    init: init,
    analyze: analyze,
    buildPlan: buildPlan,
    applyReplacements: applyReplacements,
    checkPlagiarism: checkPlagiarism
  };
})(typeof window !== 'undefined' ? window : globalThis);
