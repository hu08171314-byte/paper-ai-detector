# 论文 AI 味检测器（v2.0）

一个**本地规则初筛 + 联网大模型语义判断**双引擎的中文论文写作自查工具。
MIT 协议开源，密钥只存本地，代码里没有任何硬编码 Key。

> v2.0 的重要修正：v1.x 只是正则扫套话词库，**测不出真正 AI 写的文章**。
> v2.0 加入联网大模型深度检测，从语义、结构、信息密度层面判断，才真正具备识别能力。
> 但仍然要诚实说明：任何 AI 检测器都不是法庭证据，结果只作写作参考。

## 两种检测模式

| 模式 | 原理 | 能做什么 | 不能做什么 |
| --- | --- | --- | --- |
| **本地规则检测**（默认，离线） | 50+ 条正则匹配套话、翻译腔、冗余等 | 定位"随着…发展""综上所述""具有重要意义"这类空泛表达，给修改建议 | **不能判断作者是不是 AI**；现代 AI 不用这些词就测不出 |
| **联网 AI 深度检测**（可选，需 API） | 把全文交给大模型做语义判断 | 识别信息密度低、结构机械、正确的废话、句式均匀、缺学科细节等真正的 AI 写作特征；给出逐条原文片段与改写建议 | 不是来源鉴定，不能当证据；模型会误判，需人工复核 |

两者可同时用：本地规则快、免费、离线；联网检测准、需 Key、按量计费。

## 桌面版（推荐，双击即用）

1. 下载 `论文AI味检测器.exe`，双击运行（Windows 10/11，无需装 Python）
2. 粘贴论文文本，或点「📂 打开论文」选 .txt/.md
3. **只用本地检测**：直接点「🔍 开始检测」
4. **要用联网 AI 深度检测**：
   - 点工具栏「🌐 API 设置」→ 选服务商 → 填 API Key → 「测试连接」→「保存设置」
   - 回到主界面勾选「☑ 联网 AI 深度检测」
   - 点「🔍 开始检测」，先秒出本地结果，随后 AI 深度分析会填充到「AI 深度分析」标签页
5. 结果区标签页：
   - **高亮文本**：本地规则命中的片段按等级着色
   - **问题清单**：逐条列出命中文本与修改建议
   - **AI 深度分析**：大模型给出的 AI 味强度、逐条问题、整体改写建议
   - **自动修改稿**：只做安全表达层替换后的全文，可复制/保存
   - **重复详情**：文内自我重复与常见学术表述重合（不是全网查重）

### API 设置说明

支持所有 OpenAI 兼容的 `/chat/completions` 接口，内置预设：

| 服务商 | 默认模型 | 申请地址 |
| --- | --- | --- |
| DeepSeek（推荐，便宜） | `deepseek-chat` | platform.deepseek.com |
| 通义千问 | `qwen-plus` | dashscope.console.aliyun.com |
| Kimi（月之暗面） | `moonshot-v1-8k` | platform.moonshot.cn |
| 智谱 GLM | `glm-4-flash` | open.bigmodel.cn |
| OpenAI | `gpt-4o-mini` | platform.openai.com |
| 自定义 | 自填 | 任何兼容接口，填完整 Base URL 与模型名 |

- 密钥保存在程序同目录的 `ai_config.json`，**已加入 .gitignore**，不会进仓库
- 也支持环境变量兜底：如 `DEEPSEEK_API_KEY`、`DASHSCOPE_API_KEY` 等
- 设置窗口里可切换"显示密钥"，可先「测试连接」再保存

## 安卓版（APK）

安卓版为 v1.x 本地规则版（能力同旧版，无联网 AI 检测）。联网深度检测目前仅桌面版与命令行支持。

## 命令行版

```bash
# 本地规则检测
python main.py -f paper.txt
python main.py -t "综上所述，本研究具有重要意义。"
python main.py -f paper.txt -o report.md --html

# 配置 API（首次）
# 方式一：桌面版「API 设置」窗口保存
# 方式二：直接编辑 ai_config.json
python main.py --ai-config          # 查看当前配置（密钥打码）

# 测试连接
python main.py --test-api

# 联网 AI 深度检测（本地规则 + 大模型一起跑）
python main.py -f paper.txt --ai -o report.md --html
```

`--ai` 会在本地报告之外追加「联网 AI 深度检测」段落（Markdown/HTML 报告都会带上）。

## 评分口径

- **本地评分**（0–100）：基础 100，高危命中 -6 / 中危 -3 / 低危 -1；每千字问题数超 8 时额外扣分（最多 -20）。只反映规则命中强度，**不代表论文质量或 AI 概率**。
- **AI 味强度**（0–100，联网）：完全由大模型按语义判断，越高越像 AI 写的。0–30 基本是人写的，56+ 明显 AI 写法。
- **文内重复度**：纯离线，只检测「本文内自我重复」与「内置常见学术表述库重合」，**不是知网/Turnitin 全网查重**。自我重复率 ≈ 删掉冗余能缩减的篇幅；常见表述重合 ≈ 套话占比。

## 开源与许可

- 许可证：MIT（见 `LICENSE`），可自由使用、修改、商用
- 源码结构：

```
paper-ai-detector/
├── 论文AI味检测器.exe        # 桌面版（v2.0，双击即用）
├── gui.py                  # 桌面 GUI（tkinter）
├── ai_api.py               # 联网大模型检测（OpenAI 兼容）
├── main.py                 # 命令行入口
├── analyzer.py             # 本地规则检测引擎与评分
├── rules.py                # 规则词库，可自行扩展
├── plagiarism.py           # 文内重复检测
├── fixes.py                # 自动修改替换表
├── word_export.py          # 带批注 Word 导出
├── reporter.py             # 控制台 / Markdown / HTML 报告
├── ai_config.json          # 本地 API 配置（gitignore，不会提交）
├── tests/                  # 单元测试（AI 部分全 mock，不联网）
│   ├── test_detector.py
│   └── test_ai_api.py
└── examples/
```

- 自己打包 exe：

```bash
pip install pyinstaller
pyinstaller --onefile --noconsole --clean --name "论文AI味检测器" gui.py
```

- 自定义规则：编辑 `rules.py` 的 `RULES` 列表，按现有结构加字典即可。
- 自定义 AI 判断标准：编辑 `ai_api.py` 里的 `SYSTEM_PROMPT`。

## 免责声明

本工具是**写作自查辅助**，不是 AI 来源鉴定，也不是学术不端判定依据。
- 本地规则命中 ≠ 错误，很多限定词在学术写作里是必要的；
- 联网检测由大模型判断，存在误判，务必结合上下文人工复核；
- 学校和期刊的 AI 检测/查重结果，本工具既不能替代也不能反驳。

最终判断权永远在你手里。
