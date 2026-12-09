# 论文 AI 味检测器 — Android 版

这是 `feature/android-apk` 分支：把检测器做成可在手机上安装使用的 Android APK。

## 特点

- **离线可用**：37 条检测规则全部内置在 App 里，不需要联网、不需要服务器
- **隐私安全**：论文文本只在你的手机本地处理，不上传任何地方
- **功能对齐桌面版**：评分、三色高亮、问题清单、**离线查重率**、自动修改稿（绿色高亮）、复制/分享
- **离线查重率**：评分卡片显示查重率，「查重详情」标签页逐段列出重复文字、行号与命中参考（自我重复 + 内置常见学术表述，不等同正式数据库查重）

## 结构

```
android/
├── app/src/main/
│   ├── assets/
│   │   ├── index.html        # 手机端界面
│   │   ├── engine.js         # 检测内核（与 Python 版逻辑一致）
│   │   ├── rules.json        # 37 条规则（由 rules.py 自动生成）
│   │   ├── replacements.json # 27 条安全替换（由 fixes.py 自动生成）
│   │   └── plagiarism.json   # 30 条常见学术表述（由 plagiarism.py 自动生成，查重用）
│   ├── java/com/example/paperai/MainActivity.java  # WebView 壳 + JS 桥
│   └── res/                  # 图标、主题
├── build.gradle / settings.gradle / gradle.properties
└── build-apk.sh              # 一键构建脚本（Windows 用 build-apk.bat）
```

技术路线：原生 Android WebView 承载本地 HTML，JS 内核执行检测。检测规则与桌面版
来自同一份 `rules.py`，保证两个版本行为一致。

## 构建

在装有 JDK 11 + Android SDK（platform 33, build-tools）的环境里：

```bash
cd android
./gradlew assembleRelease
# 产物：app/build/outputs/apk/release/app-release-unsigned.apk
```

未签名的 APK 需要签名后才能安装。本项目提供 `build-apk.bat` 自动完成
「下载工具 → 构建 → 用调试密钥签名」全流程。

> 本分支为实验性移植，规则更新时需重新运行根目录下的规则导出步骤同步
> 到 `assets/rules.json`、`assets/replacements.json` 与 `assets/plagiarism.json`。
> 查重语料由 `plagiarism.py` 的 `COMMON_CORPUS` 生成，JS 内核算法与 Python 版一致。
