#!/usr/bin/env bash
# 一键构建 APK（在本项目 .buildtools 里有 JDK/SDK/Gradle 的前提下）
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
BT="$ROOT/.buildtools"

JAVA_HOME="$BT/jdk-17.0.21.1+2"
GRADLE="$BT/gradle-7.5/bin/gradle.bat"
SDK="$BT/sdk"

echo "===> 检查工具"
[ -x "$JAVA_HOME/bin/java" ] || { echo "缺少 JDK: $JAVA_HOME"; exit 1; }
[ -f "$GRADLE" ] || { echo "缺少 Gradle: $GRADLE"; exit 1; }
[ -d "$SDK/platforms/android-33" ] || { echo "缺少 SDK platform 33"; exit 1; }

echo "===> 生成 local.properties"
# Java properties 里冒号需转义、用正斜杠（反斜杠会被当转义符）
SDK_WIN=$(cd "$SDK" && pwd -W 2>/dev/null || printf '%s' "$SDK")
SDK_PROP=$(printf '%s' "$SDK_WIN" | sed 's#\\#/#g; s#:#\\:#')
printf 'sdk.dir=%s\n' "$SDK_PROP" > "$HERE/local.properties"
cat "$HERE/local.properties"

echo "===> 同步规则数据（从 Python 版生成）"
PY="C:/Users/Administrator/AppData/Local/Programs/Python/Python314/python.exe"
if [ -f "$PY" ]; then
  cd "$ROOT"
  "$PY" -c "
import json, importlib.util
spec=importlib.util.spec_from_file_location('r','rules.py'); r=importlib.util.module_from_spec(spec); spec.loader.exec_module(r)
json.dump({'rules':r.RULES,'categoryOrder':r.CATEGORY_ORDER,'levelLabel':r.LEVEL_LABEL},open('android/app/src/main/assets/rules.json','w',encoding='utf-8'),ensure_ascii=False)
spec2=importlib.util.spec_from_file_location('f','fixes.py'); f=importlib.util.module_from_spec(spec2); spec2.loader.exec_module(f)
json.dump({'safe':f.SAFE_REPLACEMENTS,'trailingPunct':f.TRAILING_PUNCT},open('android/app/src/main/assets/replacements.json','w',encoding='utf-8'),ensure_ascii=False)
print('规则已同步')
"
fi

echo "===> 构建 APK"
cd "$HERE"
export JAVA_HOME
"$GRADLE" assembleDebug --no-daemon

APK="$HERE/app/build/outputs/apk/debug/app-debug.apk"
[ -f "$APK" ] || { echo "构建失败，未找到 APK"; exit 1; }
cp "$APK" "$ROOT/论文AI味检测器.apk"
echo "===> 完成: $ROOT/论文AI味检测器.apk"
ls -lh "$ROOT/论文AI味检测器.apk"
