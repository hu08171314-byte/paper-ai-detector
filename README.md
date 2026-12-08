# 论文 AI 味检测器

一个用于扫描论文文本、标出**套话空泛、翻译腔、冗余表达、防御性写作、机械排比、空泛拔高**等常见“AI 味”表达并给出修改建议与评分的工具。

## 🖥️ 桌面版（推荐，双击即用）

不想碰命令行？用桌面版：

1. 到 [Releases 页面](../../releases/latest) 下载最新版 `paper-ai-detector.exe`（或下载仓库根目录的 `论文AI味检测器.exe`）
2. **双击**下载到的 exe 打开软件
3. 粘贴论文文本，或点「打开论文」选择 .txt/.md 文件
4. 点「开始检测」，彩色高亮的结果立刻显示
5. 需要的话点「导出报告」保存 Markdown 或 HTML

### 📌 自动修改 + Word 批注

检测完成后，工具栏会多出两个按钮：

- **📌 批注审阅稿**：导出一份 Word，**原文完全不动**，每一处 AI 味表达都挂上批注，写明分类、等级、原因和**具体修改方案**。你在 Word 里逐条看、逐条决定是否采纳。
- **📝 自动修改稿**：自动应用**可安全替换**的修改（去套话、去冗余、去绝对化用词），生成一份改好的 Word，改动处同样有批注说明原文与改文。

安全边界：自动修改**只动表达层**，不改数字、引用、单位、方法身份、结果方向、因果强度和必要限定。无法安全自动替换的（如"具有重要意义"需要你补充具体意义），只在批注里给建议，不擅自改写。

桌面版**不需要安装 Python**，Windows 10/11 直接双击运行。源码在 `gui.py`，打包命令见下方。

> 下面命令行版本的说明供开发者或喜欢终端的用户使用。

> 说明：本工具基于本地规则词库，是**表达层面的定位线索**，不是 AI 来源鉴定，也不是论文质量评分。命中不等于错误，请结合上下文判断。

## 功能

- 内置 50+ 条中文学术写作规则，覆盖 6 类问题
- 按严重程度（高/中/低）着色高亮命中片段
- 输出逐条问题清单：行号、分类、命中文本、原因、修改建议
- 给出 AI 味评分（0–100）与分类统计
- 支持导出 Markdown 与 HTML 报告
- **导出带 Word 批注的审阅稿**，每处问题挂批注写明修改方案
- **一键生成自动修改稿**，只做安全的表达层替换
- 支持直接检测文本、文件、管道输入

## 安装

无需安装依赖，需要 Python 3.6+。

> **第一次用命令行工具？** 请看 [详细使用指南](USAGE.md)，从怎么打开终端开始，手把手讲清楚。

```bash
git clone https://github.com/hu08171314-byte/paper-ai-detector.git
cd paper-ai-detector
```

## 使用

```bash
# 1. 运行内置示例
python main.py --demo

# 2. 检测一段文本
python main.py -t "综上所述，本研究具有重要意义。"

# 3. 检测文件（自动识别 utf-8 / gbk）
python main.py -f paper.txt

# 4. 检测并导出报告
python main.py -f paper.txt -o report.md --html

# 5. 管道输入
cat paper.txt | python main.py --no-text

# 6. 关闭颜色 / 不打印高亮全文
python main.py -f paper.txt --no-color --no-text
```

## 评分说明

| 项目 | 说明 |
| --- | --- |
| 基础分 | 100 |
| 高危命中 | 每处 -6 |
| 中危命中 | 每处 -3 |
| 低危命中 | 每处 -1 |
| 密度修正 | 每千字问题数超过 8 时，超出部分每点 -0.8 |

评分只反映规则命中强度，不代表论文质量或 AI 生成概率。

## 目录结构

```
paper-ai-detector/
├── 论文AI味检测器.exe   # 桌面版程序，双击即用（Windows）
├── gui.py           # 桌面版源码（tkinter）
├── main.py          # 命令行入口
├── analyzer.py      # 检测引擎与评分
├── rules.py         # 规则词库（可自行扩展）
├── fixes.py         # 自动修改方案（安全替换表）
├── word_export.py   # 带批注 Word / 修改稿导出
├── reporter.py      # 控制台 / Markdown / HTML 报告
├── tests/           # 单元测试
├── examples/        # 示例文本
└── README.md
```

## 从源码打包桌面版

```bash
pip install pyinstaller
pyinstaller --onefile --noconsole --name "论文AI味检测器" gui.py
```

生成的 exe 在 `dist/` 目录。

## 自定义规则

编辑 `rules.py` 中的 `RULES` 列表，按以下结构添加：

```python
{
    "id": "X01",
    "category": "套话空泛",
    "level": "medium",
    "pattern": r"你的正则表达式",
    "suggest": "修改建议",
    "why": "为什么算 AI 味",
}
```

## 许可证

MIT
