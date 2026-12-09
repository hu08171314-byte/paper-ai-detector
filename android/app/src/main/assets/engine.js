/* 论文 AI 味检测内核 — Android 版（与 Python 版 analyzer.py / fixes.py 逻辑一致） */
(function (global) {
  'use strict';

  var RULES_DATA = null;   // {rules, categoryOrder, levelLabel}
  var REPL_DATA = null;    // {safe, trailingPunct}
  var LEVEL_PENALTY = { high: 6, medium: 3, low: 1 };

  function init(rulesJson, replJson) {
    RULES_DATA = typeof rulesJson === 'string' ? JSON.parse(rulesJson) : rulesJson;
    REPL_DATA = typeof replJson === 'string' ? JSON.parse(replJson) : replJson;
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

  global.PaperAIEngine = {
    init: init,
    analyze: analyze,
    buildPlan: buildPlan,
    applyReplacements: applyReplacements
  };
})(typeof window !== 'undefined' ? window : globalThis);
