# -*- coding: utf-8 -*-
"""论文 AI 味检测器 — 桌面图形界面（tkinter）。

双击运行（或 python gui.py），无需命令行知识。
"""

import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from analyzer import analyze, recheck
from plagiarism import check_plagiarism
from webcheck import check_web
from reporter import markdown_report, html_report
from word_export import export_annotated, export_revised
from fixes import build_all_plans, apply_replacements

APP_TITLE = "论文 AI 味检测器"
VERSION = "2.0 桌面版 · 密度评分 + 结构指标 + 查重"

# 配色
BG = "#f5f6f8"
CARD = "#ffffff"
PRIMARY = "#2c6bed"
PRIMARY_DARK = "#1f52be"
TEXT = "#1f2329"
MUTED = "#6b7280"
HIGH_BG = "#ffd9d9"
MED_BG = "#fff2c4"
LOW_BG = "#d9f0f7"
HIGH_FG = "#c0392b"
MED_FG = "#9a6b00"
LOW_FG = "#0e6b8a"

DEMO_TEXT = """随着人工智能技术的不断发展，其在教育领域的应用日益广泛。众所周知，个性化学习具有重要意义。本文旨在探讨智能导学系统对学习效果的影响。

首先，系统能够根据学生的答题情况进行个性化推荐；其次，它可以为学生提供即时反馈；最后，系统还能生成学习报告。研究发现，实验组成绩显著高于对照组，这说明智能导学系统发挥了重要作用。

综上所述，随着技术的进一步成熟，智能导学系统必将在未来发挥更加重要的作用，为教育事业的发展做出重要贡献。"""


def app_dir():
    """返回程序所在目录（兼容 PyInstaller 打包后）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


class App:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1180x760")
        self.root.minsize(900, 600)
        self.root.configure(bg=BG)

        self.findings = []
        self.stats = None
        self.plag = None
        self.web = None
        self.online_var = tk.BooleanVar(value=True)
        self.source_text = ""
        self.source_name = "输入文本"
        self.fixed_content = ""  # 自动修改后的纯文本，供复制/保存
        self.fixed_tip_var = tk.StringVar(value="✓ 已自动应用安全修改（绿底为改动处）  ·  只动表达，不碰数字与结论")

        self._build_ui()

    # ---------- UI 构建 ----------
    def _build_ui(self):
        # 顶部标题栏
        header = tk.Frame(self.root, bg=PRIMARY, height=64)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)
        tk.Label(
            header,
            text="  " + APP_TITLE,
            font=("Microsoft YaHei UI", 16, "bold"),
            fg="white",
            bg=PRIMARY,
        ).pack(side="left", pady=12)
        tk.Label(
            header,
            text="粘贴论文段落，一键标出 AI 味表达  ·  " + VERSION + "   ",
            font=("Microsoft YaHei UI", 10),
            fg="#dbe7ff",
            bg=PRIMARY,
        ).pack(side="right", pady=12)

        # 工具栏
        toolbar = tk.Frame(self.root, bg=BG, height=52)
        toolbar.pack(fill="x", side="top", padx=12, pady=(10, 4))
        toolbar.pack_propagate(False)

        btn_style = dict(font=("Microsoft YaHei UI", 10), relief="flat", padx=12, pady=6)
        self.btn_open = tk.Button(toolbar, text="📂 打开论文", command=self.open_file, **btn_style)
        self.btn_open.pack(side="left", padx=(0, 8))
        self.btn_demo = tk.Button(toolbar, text="📝 填入示例", command=self.fill_demo, **btn_style)
        self.btn_demo.pack(side="left", padx=(0, 8))
        self.btn_clear = tk.Button(toolbar, text="🗑 清空", command=self.clear, **btn_style)
        self.btn_clear.pack(side="left", padx=(0, 8))
        self.btn_annotated = tk.Button(
            toolbar,
            text="📌 批注审阅稿",
            command=self.export_annotated_word,
            state="disabled",
            **btn_style,
        )
        self.btn_annotated.pack(side="left", padx=(0, 8))
        self.btn_revised = tk.Button(
            toolbar,
            text="📝 自动修改稿",
            command=self.export_revised_word,
            state="disabled",
            **btn_style,
        )
        self.btn_revised.pack(side="left", padx=(0, 8))

        self.chk_online = tk.Checkbutton(
            toolbar,
            text="🌐 联网查重",
            variable=self.online_var,
            font=("Microsoft YaHei UI", 10),
            bg=BG,
            fg=TEXT,
            activebackground=BG,
            selectcolor="#eaf1ff",
        )
        self.chk_online.pack(side="right", padx=(0, 10))

        self.btn_run = tk.Button(
            toolbar,
            text="🔍 开始检测",
            command=self.run_detect,
            font=("Microsoft YaHei UI", 11, "bold"),
            bg=PRIMARY,
            fg="white",
            activebackground=PRIMARY_DARK,
            activeforeground="white",
            relief="flat",
            padx=20,
            pady=8,
            cursor="hand2",
        )
        self.btn_run.pack(side="right")
        self.btn_export = tk.Button(
            toolbar,
            text="💾 导出报告",
            command=self.export_report,
            state="disabled",
            **btn_style,
        )
        self.btn_export.pack(side="right", padx=(0, 8))

        # 主体左右分栏
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=12, pady=8)

        left = tk.Frame(body, bg=CARD, highlightbackground="#e5e7eb", highlightthickness=1)
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        right = tk.Frame(body, bg=CARD, highlightbackground="#e5e7eb", highlightthickness=1)
        right.pack(side="right", fill="both", expand=True, padx=(6, 0))

        # 左侧：输入
        tk.Label(
            left,
            text="论文文本",
            font=("Microsoft YaHei UI", 11, "bold"),
            fg=TEXT,
            bg=CARD,
        ).pack(anchor="w", padx=14, pady=(12, 4))
        self.input_text = tk.Text(
            left,
            font=("Microsoft YaHei UI", 11),
            wrap="word",
            relief="flat",
            bg="#fbfbfc",
            fg=TEXT,
            padx=12,
            pady=10,
            undo=True,
        )
        self.input_text.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.input_text.insert("1.0", "在这里粘贴你的论文段落……\n\n可以是一段、一页或整篇论文的纯文本（.txt / .md）。\n\n点击右上角「开始检测」即可。")

        # 右侧：结果
        tk.Label(
            right,
            text="检测结果",
            font=("Microsoft YaHei UI", 11, "bold"),
            fg=TEXT,
            bg=CARD,
        ).pack(anchor="w", padx=14, pady=(12, 4))

        # 评分卡片
        self.score_card = tk.Frame(right, bg="#f0f4ff", highlightbackground="#dbe4ff", highlightthickness=1)
        self.score_card.pack(fill="x", padx=12, pady=(0, 8))
        self.score_var = tk.StringVar(value="评分：--   点击「开始检测」查看结果")
        tk.Label(
            self.score_card,
            textvariable=self.score_var,
            font=("Microsoft YaHei UI", 13, "bold"),
            fg=PRIMARY,
            bg="#f0f4ff",
            anchor="w",
            justify="left",
        ).pack(fill="x", padx=12, pady=9)
        self.stat_var = tk.StringVar(value="")
        tk.Label(
            self.score_card,
            textvariable=self.stat_var,
            font=("Microsoft YaHei UI", 9),
            fg=MUTED,
            bg="#f0f4ff",
            anchor="w",
            justify="left",
        ).pack(fill="x", padx=12, pady=(0, 2))
        self.plag_var = tk.StringVar(value="")
        self.plag_label = tk.Label(
            self.score_card,
            textvariable=self.plag_var,
            font=("Microsoft YaHei UI", 10, "bold"),
            fg=PRIMARY,
            bg="#f0f4ff",
            anchor="w",
            justify="left",
        )
        self.plag_label.pack(fill="x", padx=12, pady=(0, 8))

        # 结果笔记本：高亮文本 / 问题清单
        self.notebook = ttk.Notebook(right)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        # Tab 1：高亮文本
        tab_text = tk.Frame(self.notebook, bg=CARD)
        self.notebook.add(tab_text, text="高亮文本")
        self.result_text = tk.Text(
            tab_text,
            font=("Microsoft YaHei UI", 11),
            wrap="word",
            relief="flat",
            bg="#fbfbfc",
            fg=TEXT,
            padx=12,
            pady=10,
        )
        self.result_text.pack(fill="both", expand=True)
        self.result_text.insert("1.0", "检测结果会显示在这里。\n\n命中片段将按等级着色：\n  ● 红色 = 高危\n  ● 黄色 = 中危\n  ● 青色 = 低危\n\n点击「问题清单」可查看逐条修改建议。")
        self.result_text.config(state="disabled")
        self.result_text.tag_configure("high", background=HIGH_BG, foreground=HIGH_FG)
        self.result_text.tag_configure("medium", background=MED_BG, foreground=MED_FG)
        self.result_text.tag_configure("low", background=LOW_BG, foreground=LOW_FG)

        # Tab 2：问题清单
        tab_list = tk.Frame(self.notebook, bg=CARD)
        self.notebook.add(tab_list, text="问题清单")
        cols = ("no", "line", "level", "cat", "hit", "suggest")
        self.tree = ttk.Treeview(tab_list, columns=cols, show="headings", height=8)
        headers = {
            "no": ("#", 40),
            "line": ("行", 45),
            "level": ("等级", 50),
            "cat": ("分类", 90),
            "hit": ("命中文本", 220),
            "suggest": ("修改建议", 380),
        }
        for c in cols:
            self.tree.heading(c, text=headers[c][0])
            self.tree.column(c, width=headers[c][1], anchor="w")
        vsb = ttk.Scrollbar(tab_list, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        vsb.pack(side="right", fill="y", pady=8)

        # Tab 3：自动修改稿
        tab_fixed = tk.Frame(self.notebook, bg=CARD)
        self.notebook.add(tab_fixed, text="自动修改稿")
        fix_tip = tk.Frame(tab_fixed, bg="#eaf7ee", highlightbackground="#cdebd4", highlightthickness=1)
        fix_tip.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(
            fix_tip,
            textvariable=self.fixed_tip_var,
            font=("Microsoft YaHei UI", 9),
            fg="#1a7f37",
            bg="#eaf7ee",
            anchor="w",
        ).pack(side="left", padx=10, pady=7)
        self.btn_copy_fixed = tk.Button(
            fix_tip, text="📋 复制全文", command=self.copy_fixed,
            state="disabled", **btn_style
        )
        self.btn_copy_fixed.pack(side="right", padx=(4, 8), pady=4)
        self.btn_save_fixed = tk.Button(
            fix_tip, text="💾 保存 .txt", command=self.save_fixed_txt,
            state="disabled", **btn_style
        )
        self.btn_save_fixed.pack(side="right", padx=(4, 0), pady=4)

        self.fixed_text = tk.Text(
            tab_fixed,
            font=("Microsoft YaHei UI", 11),
            wrap="word",
            relief="flat",
            bg="#fbfbfc",
            fg=TEXT,
            padx=12,
            pady=10,
            spacing1=2,
            spacing3=2,
        )
        self.fixed_text.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.fixed_text.insert(
            "1.0",
            "点击「开始检测」后，这里会显示自动修改后的完整文本。\n\n"
            "改动处用绿色标出，可直接复制全文或另存为 .txt。\n"
            "需要带批注的 Word 审阅稿，请用工具栏的「📌 批注审阅稿」。",
        )
        self.fixed_text.config(state="disabled")
        self.fixed_text.tag_configure(
            "changed", background="#d9f0d9", foreground="#1a7f37"
        )

        # Tab 4：查重详情
        tab_plag = tk.Frame(self.notebook, bg=CARD)
        self.notebook.add(tab_plag, text="查重详情")
        plag_tip = tk.Frame(tab_plag, bg="#fff8e6", highlightbackground="#f0e0b0", highlightthickness=1)
        plag_tip.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(
            plag_tip,
            text="⚠ 离线估算：文中自我重复 + 内置常见学术表述重合，不等同知网/Turnitin 正式查重",
            font=("Microsoft YaHei UI", 9),
            fg=MED_FG,
            bg="#fff8e6",
            anchor="w",
            wraplength=520,
        ).pack(side="left", padx=10, pady=7)
        self.plag_summary_var = tk.StringVar(value="")
        tk.Label(
            tab_plag,
            textvariable=self.plag_summary_var,
            font=("Microsoft YaHei UI", 10, "bold"),
            fg=TEXT,
            bg=CARD,
            anchor="w",
            justify="left",
        ).pack(fill="x", padx=14, pady=(2, 6))
        cols_p = ("no", "line", "src", "hit", "ref")
        self.plag_tree = ttk.Treeview(tab_plag, columns=cols_p, show="headings", height=8)
        headers_p = {
            "no": ("#", 36),
            "line": ("行", 42),
            "src": ("来源", 80),
            "hit": ("重复文字", 230),
            "ref": ("命中参考", 320),
        }
        for c in cols_p:
            self.plag_tree.heading(c, text=headers_p[c][0])
            self.plag_tree.column(c, width=headers_p[c][1], anchor="w")
        vsb_p = ttk.Scrollbar(tab_plag, orient="vertical", command=self.plag_tree.yview)
        self.plag_tree.configure(yscrollcommand=vsb_p.set)
        self.plag_tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=(0, 8))
        vsb_p.pack(side="right", fill="y", pady=(0, 8))

        # 底部状态栏
        self.status_var = tk.StringVar(value="就绪  ·  支持粘贴文本、打开 .txt/.md 文件")
        tk.Label(
            self.root,
            textvariable=self.status_var,
            font=("Microsoft YaHei UI", 9),
            fg=MUTED,
            bg=BG,
            anchor="w",
        ).pack(fill="x", side="bottom", padx=14, pady=(0, 6))

    # ---------- 功能 ----------
    def open_file(self):
        path = filedialog.askopenfilename(
            title="选择论文文件",
            filetypes=[("文本文件", "*.txt *.md"), ("所有文件", "*.*")],
        )
        if not path:
            return
        for enc in ("utf-8", "utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=enc) as fh:
                    content = fh.read()
                break
            except UnicodeDecodeError:
                continue
        else:
            messagebox.showerror("错误", "无法读取文件编码，请另存为 UTF-8 的 txt 文件。")
            return
        self.input_text.delete("1.0", "end")
        self.input_text.insert("1.0", content)
        self.source_name = os.path.basename(path)
        self.status_var.set("已打开：{0}".format(path))

    def fill_demo(self):
        self.input_text.delete("1.0", "end")
        self.input_text.insert("1.0", DEMO_TEXT)
        self.source_name = "内置示例"
        self.status_var.set("已填入示例文本，点击「开始检测」试试。")

    def clear(self):
        self.input_text.delete("1.0", "end")
        self.result_text.config(state="normal")
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", "检测结果会显示在这里。\n\n命中片段将按等级着色：\n  ● 红色 = 高危\n  ● 黄色 = 中危\n  ● 青色 = 低危\n\n点击「问题清单」可查看逐条修改建议。")
        self.result_text.config(state="disabled")
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.score_var.set("评分：--   点击「开始检测」查看结果")
        self.stat_var.set("")
        self.plag_var.set("")
        self.plag_summary_var.set("")
        for item in self.plag_tree.get_children():
            self.plag_tree.delete(item)
        self.fixed_content = ""
        self.fixed_text.config(state="normal")
        self.fixed_text.delete("1.0", "end")
        self.fixed_text.insert(
            "1.0",
            "点击「开始检测」后，这里会显示自动修改后的完整文本。\n\n"
            "改动处用绿色标出，可直接复制全文或另存为 .txt。\n"
            "需要带批注的 Word 审阅稿，请用工具栏的「📌 批注审阅稿」。",
        )
        self.fixed_text.config(state="disabled")
        self.btn_copy_fixed.config(state="disabled")
        self.btn_save_fixed.config(state="disabled")
        self.btn_export.config(state="disabled")
        self.btn_annotated.config(state="disabled")
        self.btn_revised.config(state="disabled")
        self.findings = []
        self.stats = None
        self.plag = None
        self.web = None
        self.status_var.set("已清空")

    def run_detect(self):
        text = self.input_text.get("1.0", "end-1c")
        if not text.strip():
            messagebox.showwarning("提示", "请先粘贴论文文本或点击「填入示例」。")
            return
        self.btn_run.config(state="disabled", text="检测中…")
        self.status_var.set("正在检测…")
        self.root.update_idletasks()
        # 用线程避免界面卡死
        t = threading.Thread(target=self._do_detect, args=(text,), daemon=True)
        t.start()

    def _do_detect(self, text):
        try:
            findings, stats = analyze(text)
            plag = check_plagiarism(text)
            web = check_web(text) if self.online_var.get() else None
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("检测出错", str(e)))
            self.root.after(0, self._reset_btn)
            return
        self.root.after(0, lambda: self._show_result(text, findings, stats, plag, web))

    def _reset_btn(self):
        self.btn_run.config(state="normal", text="🔍 开始检测")

    def _show_result(self, text, findings, stats, plag, web=None):
        self.source_text = text
        self.findings = findings
        self.stats = stats
        self.plag = plag
        self.web = web

        # 评分卡片
        score = stats["score"]
        grade = stats["grade"]
        self.score_var.set("评分：{0}/100  —  {1}".format(score, grade))
        self.stat_var.set(
            "字符数 {0}   ·   问题 {1} 处（每千字 {2}）   ·   高 {3} / 中 {4} / 低 {5}".format(
                stats["chars"],
                stats["total"],
                stats["per_1000_chars"],
                stats["by_level"]["high"],
                stats["by_level"]["medium"],
                stats["by_level"]["low"],
            )
        )
        struct_flags = (stats.get("structure") or {}).get("flags") or []
        if struct_flags:
            self.stat_var.set(self.stat_var.get() + "   ·   结构提示 {0} 项".format(len(struct_flags)))
        # 评分卡片颜色（与新分档对齐：≥80 自然 / 50–80 有问题 / <50 明显）
        if score >= 80:
            color, bg = "#1a7f37", "#eaf7ee"
        elif score >= 50:
            color, bg = "#9a6b00", "#fff8e6"
        else:
            color, bg = "#c0392b", "#fdeceb"
        self.score_card.config(bg=bg)
        for w in self.score_card.winfo_children():
            w.config(bg=bg, fg=color)

        # 查重率
        pr = plag.rate
        pcolor = "#1a7f37" if pr < 10 else ("#9a6b00" if pr < 25 else "#c0392b")
        self.plag_var.set("查重率（离线估算）：{0}%  —  {1}".format(pr, plag.level))
        self.plag_label.config(fg=pcolor)  # 评分卡片统一染色后恢复查重标签色
        web_note = ""
        if web is not None:
            state = "联网" if web.online else "离线兜底"
            web_note = "   ·   网络重合度 {0}%（{1}，命中 {2}/{3}）".format(
                web.rate, state, web.hit_snippets, web.total_snippets
            )
        self.plag_summary_var.set(
            "重复字数 {0}/{1}   ·   公共语料重合 {2} 字   ·   自我重复 {3} 字{4}".format(
                plag.dup_chars, plag.total_chars,
                plag.by_source.get("公共语料", 0), plag.by_source.get("自我重复", 0),
                web_note,
            )
        )
        for item in self.plag_tree.get_children():
            self.plag_tree.delete(item)
        row = 0
        for i, seg in enumerate(plag.segments, 1):
            row += 1
            self.plag_tree.insert(
                "", "end",
                values=(
                    row, seg.line, seg.source,
                    seg.text.replace("\n", " "),
                    seg.matched.replace("\n", " "),
                ),
            )
        # 联网命中片段追加到查重详情
        if web is not None and web.hits:
            for h in web.hits:
                row += 1
                ref = "《{0}》 {1}".format(h.title, h.snippet_ref)
                self.plag_tree.insert(
                    "", "end",
                    values=(
                        row, h.line, "网络重合",
                        h.snippet.replace("\n", " "),
                        ref.replace("\n", " "),
                    ),
                )

        # 高亮文本
        self.result_text.config(state="normal")
        self.result_text.delete("1.0", "end")
        cursor = 0
        for f in findings:
            if f.start < cursor:
                continue
            self.result_text.insert("end", text[cursor:f.start])
            self.result_text.insert("end", f.text, f.level)
            cursor = f.end
        self.result_text.insert("end", text[cursor:])
        self.result_text.config(state="disabled")

        # 问题清单
        for item in self.tree.get_children():
            self.tree.delete(item)
        level_cn = {"high": "高", "medium": "中", "low": "低"}
        for i, f in enumerate(findings, 1):
            self.tree.insert(
                "",
                "end",
                values=(
                    i,
                    f.line,
                    level_cn[f.level],
                    f.category,
                    f.text.replace("\n", " "),
                    f.suggestion,
                ),
            )

        # 结构指标：整篇节奏异常是“提示”，不是某句话的问题，单独排在清单末尾
        structure = stats.get("structure") or {}
        for note in structure.get("flags", []):
            self.tree.insert(
                "",
                "end",
                values=("—", "全文", "提示", "结构", "", note),
            )

        # 自动修改稿（直显）
        plans = build_all_plans(text, findings)
        revised, changes = apply_replacements(text, plans)
        # 改稿后复检：统计仍残留、需人工处理的 AI 味表达
        re_findings, re_stats = recheck(revised)
        if re_stats["total"] > 0:
            self.fixed_tip_var.set(
                "✓ 已自动应用安全修改（绿底为改动处）  ·  改稿后仍残留 {0} 处需人工处理".format(
                    re_stats["total"]
                )
            )
        else:
            self.fixed_tip_var.set("✓ 已自动应用安全修改，复检未发现残留 AI 味表达")
        self.fixed_content = revised
        self.fixed_text.config(state="normal")
        self.fixed_text.delete("1.0", "end")
        cursor = 0
        # changes: (start, end, old, new, finding, new_start, new_end)
        for ch in sorted(changes, key=lambda c: c[5]):
            ns, ne = ch[5], ch[6]
            if ns < cursor:
                continue
            self.fixed_text.insert("end", revised[cursor:ns])
            if ne > ns:
                self.fixed_text.insert("end", revised[ns:ne], "changed")
            cursor = ne
        self.fixed_text.insert("end", revised[cursor:])
        self.fixed_text.config(state="disabled")
        self.btn_copy_fixed.config(state="normal")
        self.btn_save_fixed.config(state="normal")

        self.btn_export.config(state="normal")
        self.btn_annotated.config(state="normal")
        self.btn_revised.config(state="normal")
        self.btn_run.config(state="normal", text="🔍 开始检测")
        web_rate = "{0}%".format(web.rate) if web is not None else "—"
        self.status_var.set(
            "检测完成：问题 {0} 处 / 评分 {1}  ·  查重率 {2}%  ·  网络重合度 {3}  ·  自动修改 {4} 处  ·  改稿后残留 {5} 处".format(
                stats["total"], score, plag.rate, web_rate, len(changes), re_stats["total"]
            )
        )

    def export_report(self):
        if not self.stats:
            return
        path = filedialog.asksaveasfilename(
            title="保存报告",
            defaultextension=".md",
            filetypes=[("Markdown 报告", "*.md"), ("HTML 报告", "*.html")],
            initialfile="AI味检测报告.md",
        )
        if not path:
            return
        try:
            if path.lower().endswith(".html"):
                content = html_report(self.source_text, self.findings, self.stats, self.source_name, self.plag, web=self.web)
            else:
                content = markdown_report(self.source_text, self.findings, self.stats, self.source_name, self.plag, web=self.web)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
            self.status_var.set("报告已保存：{0}".format(path))
            messagebox.showinfo("完成", "报告已保存：\n{0}".format(path))
        except Exception as e:
            messagebox.showerror("保存失败", str(e))

    def export_annotated_word(self):
        if not self.stats:
            return
        path = filedialog.asksaveasfilename(
            title="保存批注审阅稿（原文 + 批注）",
            defaultextension=".docx",
            filetypes=[("Word 文档", "*.docx")],
            initialfile="AI味检测_批注审阅稿.docx",
        )
        if not path:
            return
        try:
            stats = dict(self.stats)
            if self.plag:
                stats["plag_rate"] = self.plag.rate
                stats["plag_level"] = self.plag.level
            export_annotated(
                self.source_text, self.findings, stats, path, self.source_name
            )
            self.status_var.set("批注审阅稿已保存：{0}".format(path))
            messagebox.showinfo(
                "完成",
                "批注审阅稿已保存：\n{0}\n\n原文保持不变，每处问题都挂了 Word 批注，"
                "写明原因和修改方案。在 Word 中逐条查看、决定是否采纳。".format(path),
            )
        except Exception as e:
            messagebox.showerror("保存失败", str(e))

    def export_revised_word(self):
        if not self.stats:
            return
        path = filedialog.asksaveasfilename(
            title="保存自动修改稿",
            defaultextension=".docx",
            filetypes=[("Word 文档", "*.docx")],
            initialfile="AI味检测_自动修改稿.docx",
        )
        if not path:
            return
        try:
            stats = dict(self.stats)
            if self.plag:
                stats["plag_rate"] = self.plag.rate
                stats["plag_level"] = self.plag.level
            out, revised, changes = export_revised(
                self.source_text, self.findings, stats, path, self.source_name
            )
            self.status_var.set(
                "自动修改稿已保存：{0}（应用 {1} 处安全修改）".format(path, len(changes))
            )
            messagebox.showinfo(
                "完成",
                "自动修改稿已保存：\n{0}\n\n已自动应用 {1} 处安全修改（去套话、去冗余、"
                "去绝对化用词），改动处有批注说明。\n"
                "数字、引用、结论、因果方向均未改动；其余问题请查看批注审阅稿自行决定。".format(
                    path, len(changes)
                ),
            )
        except Exception as e:
            messagebox.showerror("保存失败", str(e))

    def copy_fixed(self):
        if not self.fixed_content:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(self.fixed_content)
        self.root.update()
        self.status_var.set("已将自动修改稿全文复制到剪贴板，可直接粘贴到论文中。")

    def save_fixed_txt(self):
        if not self.fixed_content:
            return
        path = filedialog.asksaveasfilename(
            title="保存自动修改稿",
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
            initialfile="AI味检测_自动修改稿.txt",
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.fixed_content)
            self.status_var.set("自动修改稿已保存：{0}".format(path))
            messagebox.showinfo("完成", "自动修改稿已保存：\n{0}".format(path))
        except Exception as e:
            messagebox.showerror("保存失败", str(e))


def main():
    root = tk.Tk()
    try:
        # Windows 高分屏清晰显示
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    app = App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
