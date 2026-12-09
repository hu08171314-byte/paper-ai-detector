/* 论文 AI 味检测内核 — Android 版（与 Python 版 analyzer.py / fixes.py 逻辑一致） */
(function (global) {
  'use strict';

  var RULES_DATA = null;   // {rules, categoryOrder, levelLabel}
  var REPL_DATA = null;    // {safe, trailingPunct}
  var PLAG_DATA = null;    // {n, corpus, bands, note}
  var LEVEL_PENALTY = { high: 6, medium: 3, low: 1 };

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

  /* 扫描文本，返回 {findings, stats} */
  function analyze(text) {
    var findings = [];
    RULES_DATA.rules.forEach(function (rule) {
      var re;
      try { re = new RegExp(rule.pattern, 'g'); } catch (e) { return; }
      var m;
      while ((m = re.exec(text)) !== null) {
        if (m[0].length === 0) { re.lastIndex++; continue; }
        findings.push({
          ruleId: rule.id,
          category: rule.category,
          level: rule.level,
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

    var order = RULES_DATA.categoryOrder;
    var stats = {
      total: findings.length,
      byCategory: {},
      byLevel: { high: 0, medium: 0, low: 0 },
      chars: text.trim().length,
      per1000: 0,
      score: 100,
      grade: ''
    };
    order.forEach(function (c) { stats.byCategory[c] = 0; });
    findings.forEach(function (f) {
      stats.byCategory[f.category] = (stats.byCategory[f.category] || 0) + 1;
      stats.byLevel[f.level]++;
    });
    if (stats.chars > 0) {
      stats.per1000 = Math.round(findings.length / stats.chars * 1000 * 100) / 100;
    }
    var penalty = findings.reduce(function (s, f) { return s + LEVEL_PENALTY[f.level]; }, 0);
    var densityExtra = 0;
    if (stats.chars >= 300 && stats.per1000 > 8) {
      densityExtra = Math.min(20, (stats.per1000 - 8) * 0.5);
    }
    stats.score = Math.max(0, Math.round((100 - penalty - densityExtra) * 10) / 10);
    var s = stats.score;
    if (s >= 90) stats.grade = '自然，AI 味很低';
    else if (s >= 75) stats.grade = '较自然，少量痕迹';
    else if (s >= 60) stats.grade = 'AI 味较明显';
    else if (s >= 40) stats.grade = 'AI 味明显，建议修改';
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
