# 论文 AI 味检测器

一个纯 Python、零第三方依赖的命令行工具，用于扫描论文文本，标出**套话空泛、翻译腔、冗余表达、防御性写作、机械排比、空泛拔高**等常见“AI 味”表达，并给出修改建议与评分。

> 说明：本工具基于本地规则词库，是**表达层面的定位线索**，不是 AI 来源鉴定，也不是论文质量评分。命中不等于错误，请结合上下文判断。

## 功能

- 内置 50+ 条中文学术写作规则，覆盖 6 类问题
- 按严重程度（高/中/低）着色高亮命中片段
- 输出逐条问题清单：行号、分类、命中文本、原因、修改建议
- 给出 AI 味评分（0–100）与分类统计
- 支持导出 Markdown 与 HTML 报告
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
├── main.py          # 命令行入口
├── analyzer.py      # 检测引擎与评分
├── rules.py         # 规则词库（可自行扩展）
├── reporter.py      # 控制台 / Markdown / HTML 报告
├── tests/           # 单元测试
├── examples/        # 示例文本
└── README.md
```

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
