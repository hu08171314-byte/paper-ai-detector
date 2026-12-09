# -*- coding: utf-8 -*-
"""论文 AI 味检测器 — 桌面图形界面（tkinter）。

双击运行（或 python gui.py），无需命令行知识。
"""

import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from analyzer import analyze
from plagiarism import check_plagiarism
from reporter import markdown_report, html_report
from word_export import export_annotated, export_revised
from fixes import build_all_plans, apply_replacements
import ai_api

APP_TITLE = "论文 AI 味检测器"
VERSION = "2.0 桌面版 · 本地规则 + 联网大模型深度检测"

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
        self.ai_result = None  # 联网 AI 深度检测结果 AIDeepResult
        self.source_text = ""
        self.source_name = "输入文本"
        self.fixed_content = ""  # 自动修改后的纯文本，供复制/保存
        self.api_cfg = ai_api.load_config()
        self.ai_enabled = tk.BooleanVar(value=False)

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
        self.btn_api = tk.Button(
            toolbar, text="🌐 API 设置", command=self.open_api_settings, **btn_style
        )
        self.btn_api.pack(side="left", padx=(0, 8))
        self.chk_ai = tk.Checkbutton(
            toolbar,
            text="联网 AI 深度检测",
            variable=self.ai_enabled,
            font=("Microsoft YaHei UI", 10),
            bg=BG,
            fg=PRIMARY,
            activebackground=BG,
            selectcolor="white",
        )
        self.chk_ai.pack(side="left", padx=(0, 8))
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

        # Tab 3：AI 深度分析（联网大模型）
        tab_ai = tk.Frame(self.notebook, bg=CARD)
        self.notebook.add(tab_ai, text="AI 深度分析")
        ai_tip = tk.Frame(tab_ai, bg="#eef3ff", highlightbackground="#dbe4ff", highlightthickness=1)
        ai_tip.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(
            ai_tip,
            text="🌐 需先在「API 设置」填 Key 并勾选「联网 AI 深度检测」。大模型从语义与结构层面判断，非关键词匹配。",
            font=("Microsoft YaHei UI", 9),
            fg=PRIMARY,
            bg="#eef3ff",
            anchor="w",
            wraplength=520,
        ).pack(side="left", padx=10, pady=7)
        self.ai_summary_var = tk.StringVar(value="尚未进行联网深度检测。")
        tk.Label(
            tab_ai,
            textvariable=self.ai_summary_var,
            font=("Microsoft YaHei UI", 11, "bold"),
            fg=PRIMARY,
            bg=CARD,
            anchor="w",
            justify="left",
            wraplength=520,
        ).pack(fill="x", padx=14, pady=(2, 6))
        # AI 问题清单表格
        cols_ai = ("no", "line", "level", "quote", "reason", "suggest")
        self.ai_tree = ttk.Treeview(tab_ai, columns=cols_ai, show="headings", height=8)
        headers_ai = {
            "no": ("#", 36),
            "line": ("行", 42),
            "level": ("等级", 46),
            "quote": ("原文片段", 180),
            "reason": ("为什么像 AI", 220),
            "suggest": ("修改建议", 260),
        }
        for c in cols_ai:
            self.ai_tree.heading(c, text=headers_ai[c][0])
            self.ai_tree.column(c, width=headers_ai[c][1], anchor="w")
        vsb_ai = ttk.Scrollbar(tab_ai, orient="vertical", command=self.ai_tree.yview)
        self.ai_tree.configure(yscrollcommand=vsb_ai.set)
        self.ai_tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=(0, 4))
        vsb_ai.pack(side="right", fill="y", pady=(0, 4))
        # 整体改写建议
        tk.Label(
            tab_ai,
            text="整体改写建议",
            font=("Microsoft YaHei UI", 10, "bold"),
            fg=TEXT,
            bg=CARD,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(2, 2))
        self.ai_tips_text = tk.Text(
            tab_ai, font=("Microsoft YaHei UI", 10), wrap="word", relief="flat",
            bg="#fbfbfc", fg=TEXT, padx=10, pady=6, height=5,
        )
        self.ai_tips_text.pack(fill="x", padx=12, pady=(0, 10))
        self.ai_tips_text.insert("1.0", "勾选「联网 AI 深度检测」并填写 API Key 后，整体改写建议会显示在这里。")
        self.ai_tips_text.config(state="disabled")

        # Tab 4：自动修改稿
        tab_fixed = tk.Frame(self.notebook, bg=CARD)
        self.notebook.add(tab_fixed, text="自动修改稿")
        fix_tip = tk.Frame(tab_fixed, bg="#eaf7ee", highlightbackground="#cdebd4", highlightthickness=1)
        fix_tip.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(
            fix_tip,
            text="✓ 已自动应用安全修改（绿底为改动处）  ·  只动表达，不碰数字与结论",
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

        # Tab 5：重复详情
        tab_plag = tk.Frame(self.notebook, bg=CARD)
        self.notebook.add(tab_plag, text="重复详情")
        plag_tip = tk.Frame(tab_plag, bg="#fff8e6", highlightbackground="#f0e0b0", highlightthickness=1)
        plag_tip.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(
            plag_tip,
            text="⚠ 口径：只检测「本文内自我重复」与「与内置常见学术表述库的重合」，"
                 "不与他人论文或任何数据库比对，不是知网 / Turnitin 那类全网查重。",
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
        cols_p = ("no", "line", "src", "hit", "ref", "ai")
        self.plag_tree = ttk.Treeview(tab_plag, columns=cols_p, show="headings", height=8)
        headers_p = {
            "no": ("#", 36),
            "line": ("行", 42),
            "src": ("来源", 90),
            "hit": ("重复文字", 210),
            "ref": ("说明", 160),
            "ai": ("AI味", 44),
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
        self.ai_result = None
        self.ai_summary_var.set("尚未进行联网深度检测。")
        for item in self.ai_tree.get_children():
            self.ai_tree.delete(item)
        self.ai_tips_text.config(state="normal")
        self.ai_tips_text.delete("1.0", "end")
        self.ai_tips_text.insert("1.0", "勾选「联网 AI 深度检测」并填写 API Key 后，整体改写建议会显示在这里。")
        self.ai_tips_text.config(state="disabled")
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
            plag = check_plagiarism(text, findings=findings)
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("检测出错", str(e)))
            self.root.after(0, self._reset_btn)
            return

        # 先展示本地结果，不等网络
        self.root.after(0, lambda: self._show_result(text, findings, stats, plag, ai_result=None))

        if not self.ai_enabled.get():
            return

        # 联网 AI 深度检测（在线程里，不卡界面）
        def progress(msg):
            self.root.after(0, lambda m=msg: self.status_var.set("🌐 " + m))

        ai_result = ai_api.detect_with_api(text, cfg=self.api_cfg, progress=progress)
        self.root.after(0, lambda r=ai_result: self._update_ai_result(r))

    def _reset_btn(self):
        self.btn_run.config(state="normal", text="🔍 开始检测")

    def _update_ai_result(self, ai_result):
        """联网检测返回后，刷新 AI 深度分析标签页并更新状态栏。"""
        self.ai_result = ai_result
        for item in self.ai_tree.get_children():
            self.ai_tree.delete(item)
        if not ai_result.ok:
            self.ai_summary_var.set("联网检测失败：" + ai_result.error)
            self.status_var.set("联网检测失败：" + ai_result.error[:80])
            return
        self.ai_summary_var.set(
            "AI 味强度 {0}/100 — {1}　|　模型 {2}\n{3}".format(
                ai_result.score, ai_result.verdict, ai_result.model, ai_result.summary
            )
        )
        for i, iss in enumerate(ai_result.issues, 1):
            self.ai_tree.insert(
                "", "end",
                values=(
                    i,
                    iss.line or "-",
                    iss.severity,
                    iss.quote.replace("\n", " "),
                    iss.reason,
                    iss.suggestion,
                ),
            )
        self.ai_tips_text.config(state="normal")
        self.ai_tips_text.delete("1.0", "end")
        if ai_result.rewrite_tips:
            self.ai_tips_text.insert(
                "1.0", "\n".join("{0}. {1}".format(i, t) for i, t in enumerate(ai_result.rewrite_tips, 1))
            )
        else:
            self.ai_tips_text.insert("1.0", "（模型未给出整体改写建议）")
        self.ai_tips_text.config(state="disabled")
        self.status_var.set(
            "联网检测完成：AI 味强度 {0}/100 — {1}（{2}），定位 {3} 处语义问题".format(
                ai_result.score, ai_result.verdict, ai_result.model, len(ai_result.issues)
            )
        )

    def _show_result(self, text, findings, stats, plag, ai_result=None):
        self.source_text = text
        self.findings = findings
        self.stats = stats
        self.plag = plag
        if ai_result is None:
            self.ai_result = None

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
        # 评分卡片颜色
        if score >= 75:
            color, bg = "#1a7f37", "#eaf7ee"
        elif score >= 40:
            color, bg = "#9a6b00", "#fff8e6"
        else:
            color, bg = "#c0392b", "#fdeceb"
        self.score_card.config(bg=bg)
        for w in self.score_card.winfo_children():
            w.config(bg=bg, fg=color)

        # 文内重复度
        pr = plag.rate
        pcolor = "#1a7f37" if pr < 10 else ("#9a6b00" if pr < 25 else "#c0392b")
        self.plag_var.set(
            "文内重复度：{0}%  —  {1}   （自我重复 {2}% · 常见表述 {3}%）".format(
                pr, plag.level, plag.self_rate, plag.common_rate
            )
        )
        self.plag_label.config(fg=pcolor)  # 评分卡片统一染色后恢复该标签色
        self.plag_summary_var.set(
            "自我重复 {0} 字（可精简的冗余篇幅）   ·   常见学术表述重合 {1} 字（通用套话占比）   ·   统计字数 {2}".format(
                plag.self_chars, plag.common_chars, plag.total_chars,
            )
        )
        for item in self.plag_tree.get_children():
            self.plag_tree.delete(item)
        for i, seg in enumerate(plag.segments, 1):
            if seg.source == "自我重复":
                ref = "第 {0} 行重复 {1} 次".format(seg.ref_line, seg.count)
            elif seg.source == "常见表述":
                ref = "命中通用句式 {0} 处".format(seg.count)
            else:
                ref = "自我重复 + 常见表述"
            self.plag_tree.insert(
                "", "end",
                values=(
                    i, seg.line, seg.source,
                    seg.text.replace("\n", " "),
                    ref,
                    "是" if seg.ai_hit else "",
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

        # 自动修改稿（直显）
        plans = build_all_plans(text, findings)
        revised, changes = apply_replacements(text, plans)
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
        ai_note = ""
        if self.ai_enabled.get():
            ai_note = "  ·  联网 AI 检测中…（见「AI 深度分析」标签）"
        self.status_var.set(
            "本地检测完成：问题 {0} 处 / 评分 {1}  ·  文内重复 {2}%（自我 {3}% · 套话 {4}%）  ·  自动修改 {5} 处{6}".format(
                stats["total"], score, plag.rate, plag.self_rate, plag.common_rate, len(changes), ai_note
            )
        )

    def open_api_settings(self):
        """打开 API 设置对话框：选服务商、填 Key、测试连接、保存。"""
        win = tk.Toplevel(self.root)
        win.title("API 设置（联网 AI 深度检测）")
        win.geometry("640x760")
        win.resizable(True, True)
        win.minsize(560, 560)
        win.configure(bg=BG)
        win.transient(self.root)
        win.grab_set()

        cfg = dict(self.api_cfg)
        tk.Label(
            win, text="🌐 联网 AI 深度检测设置",
            font=("Microsoft YaHei UI", 14, "bold"), fg=PRIMARY, bg=BG, anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 4))
        tk.Label(
            win,
            text="密钥只保存在本地 ai_config.json（已加入 .gitignore），不会上传，代码里没有任何硬编码 Key。",
            font=("Microsoft YaHei UI", 9), fg=MUTED, bg=BG, anchor="w", wraplength=560,
        ).pack(fill="x", padx=18, pady=(0, 12))

        form = tk.Frame(win, bg=CARD, highlightbackground="#e5e7eb", highlightthickness=1)
        form.pack(fill="x", padx=18, pady=(0, 4))

        # 服务商下拉
        tk.Label(form, text="服务商预设", font=("Microsoft YaHei UI", 10, "bold"), fg=TEXT, bg=CARD).pack(anchor="w", padx=14, pady=(14, 2))
        provider_names = {k: v["name"] for k, v in ai_api.PRESETS.items()}
        name_to_key = {v: k for k, v in provider_names.items()}
        prov_var = tk.StringVar(value=provider_names.get(cfg.get("provider", "custom"), "自定义（OpenAI 兼容）"))
        prov_combo = ttk.Combobox(
            form, textvariable=prov_var, values=list(provider_names.values()),
            state="readonly", font=("Microsoft YaHei UI", 10),
        )
        prov_combo.pack(fill="x", padx=14, pady=(0, 4))
        note_var = tk.StringVar(value=ai_api.PRESETS.get(cfg.get("provider", "custom"), {}).get("note", ""))
        tk.Label(form, textvariable=note_var, font=("Microsoft YaHei UI", 9), fg=MUTED, bg=CARD, anchor="w", wraplength=540, justify="left").pack(fill="x", padx=14, pady=(0, 10))

        def on_provider_change(event=None):
            key = name_to_key.get(prov_var.get(), "custom")
            p = ai_api.PRESETS.get(key, {})
            note_var.set(p.get("note", ""))
            cfg["base_url"] = p.get("base_url", "")
            cfg["model"] = p.get("model", "")
            base_var.set(cfg["base_url"])
            model_var.set(cfg["model"])

        prov_combo.bind("<<ComboboxSelected>>", on_provider_change)

        # Base URL
        tk.Label(form, text="Base URL（接口根地址）", font=("Microsoft YaHei UI", 10, "bold"), fg=TEXT, bg=CARD).pack(anchor="w", padx=14, pady=(4, 2))
        base_var = tk.StringVar(value=cfg.get("base_url", ""))
        tk.Entry(form, textvariable=base_var, font=("Consolas", 10), relief="solid", bd=1).pack(fill="x", padx=14, pady=(0, 8))

        # API Key
        tk.Label(form, text="API Key", font=("Microsoft YaHei UI", 10, "bold"), fg=TEXT, bg=CARD).pack(anchor="w", padx=14, pady=(4, 2))
        key_var = tk.StringVar(value=cfg.get("api_key", ""))
        key_entry = tk.Entry(form, textvariable=key_var, font=("Consolas", 10), relief="solid", bd=1, show="•")
        key_entry.pack(fill="x", padx=14, pady=(0, 4))
        show_var = tk.BooleanVar(value=False)

        def toggle_key():
            key_entry.config(show="" if show_var.get() else "•")

        tk.Checkbutton(form, text="显示密钥", variable=show_var, command=toggle_key,
                       font=("Microsoft YaHei UI", 9), fg=MUTED, bg=CARD,
                       activebackground=CARD, selectcolor="white").pack(anchor="w", padx=14)

        # 模型名
        tk.Label(form, text="模型名", font=("Microsoft YaHei UI", 10, "bold"), fg=TEXT, bg=CARD).pack(anchor="w", padx=14, pady=(8, 2))
        model_var = tk.StringVar(value=cfg.get("model", ""))
        tk.Entry(form, textvariable=model_var, font=("Consolas", 10), relief="solid", bd=1).pack(fill="x", padx=14, pady=(0, 8))

        hint_var = tk.StringVar(value="")
        tk.Label(form, textvariable=hint_var, font=("Microsoft YaHei UI", 9), fg=MED_FG, bg=CARD, anchor="w", wraplength=540, justify="left").pack(fill="x", padx=14, pady=(4, 8))

        def collect_cfg():
            key = name_to_key.get(prov_var.get(), "custom")
            c = dict(cfg)
            c["provider"] = key
            c["base_url"] = base_var.get().strip()
            c["api_key"] = key_var.get().strip()
            c["model"] = model_var.get().strip()
            return c

        def do_save():
            c = collect_cfg()
            if not c["base_url"] or not c["model"]:
                hint_var.set("请填写 Base URL 和模型名。")
                return
            try:
                path = ai_api.save_config(c)
                self.api_cfg = ai_api.load_config()
                hint_var.set("✓ 已保存：{0}".format(path))
            except Exception as e:
                hint_var.set("保存失败：" + str(e))

        def do_test():
            c = collect_cfg()
            hint_var.set("正在测试连接…")
            win.update_idletasks()

            def worker():
                ok, msg = ai_api.test_connection(c)
                self.root.after(0, lambda: hint_var.set(("✓ " if ok else "✗ ") + msg))

            threading.Thread(target=worker, daemon=True).start()

        dlg_btn_style = dict(font=("Microsoft YaHei UI", 10), relief="flat", padx=12, pady=6)
        btn_frame = tk.Frame(win, bg=BG)
        btn_frame.pack(fill="x", padx=18, pady=12)
        tk.Button(btn_frame, text="🔌 测试连接", command=do_test, **dlg_btn_style).pack(side="left", padx=(0, 8))
        tk.Button(btn_frame, text="💾 保存设置", command=do_save, bg=PRIMARY, fg="white",
                  activebackground=PRIMARY_DARK, activeforeground="white",
                  font=("Microsoft YaHei UI", 10), relief="flat", padx=14, pady=6).pack(side="right")
        tk.Button(btn_frame, text="关闭", command=win.destroy, **dlg_btn_style).pack(side="right", padx=(0, 8))

        # 提示：勾选后才会调用
        tk.Label(
            win,
            text="填写并保存后，回到主界面勾选「联网 AI 深度检测」，再点「开始检测」。",
            font=("Microsoft YaHei UI", 9), fg=MUTED, bg=BG, anchor="w", wraplength=560,
        ).pack(fill="x", padx=18, pady=(0, 14))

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
                content = html_report(self.source_text, self.findings, self.stats, self.source_name, self.plag, self.ai_result)
            else:
                content = markdown_report(self.source_text, self.findings, self.stats, self.source_name, self.plag, self.ai_result)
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
                stats["plag_self_rate"] = self.plag.self_rate
                stats["plag_common_rate"] = self.plag.common_rate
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
                stats["plag_self_rate"] = self.plag.self_rate
                stats["plag_common_rate"] = self.plag.common_rate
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
