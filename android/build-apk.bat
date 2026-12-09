@echo off
chcp 65001 >nul
REM 一键构建 APK（Windows）。依赖 .buildtools 目录里的 JDK17/SDK/Gradle。
setlocal
set "ROOT=%~dp0.."
set "BT=%ROOT%\.buildtools"
set "HERE=%~dp0"

set "JAVA_HOME=%BT%\jdk-17.0.21.1+2"
set "GRADLE=%BT%\gradle-7.5\bin\gradle.bat"
set "SDK=%BT%\sdk"

echo ===^> 检查工具
if not exist "%JAVA_HOME%\bin\java.exe" (echo 缺少 JDK: %JAVA_HOME% & exit /b 1)
if not exist "%GRADLE%" (echo 缺少 Gradle: %GRADLE% & exit /b 1)
if not exist "%SDK%\platforms\android-33" (echo 缺少 SDK platform 33 & exit /b 1)

echo ===^> 生成 local.properties
set "SDKPOSIX=%SDK:\=/%"
> "%HERE%local.properties" echo sdk.dir=%SDKPOSIX%

echo ===^> 构建 APK
cd /d "%HERE%"
call "%GRADLE%" assembleDebug --no-daemon
if errorlevel 1 (echo 构建失败 & exit /b 1)

set "APK=%HERE%app\build\outputs\apk\debug\app-debug.apk"
if not exist "%APK%" (echo 未找到 APK & exit /b 1)
copy /Y "%APK%" "%ROOT%\论文AI味检测器.apk" >nul
echo ===^> 完成: %ROOT%\论文AI味检测器.apk
dir "%ROOT%\论文AI味检测器.apk"
endlocal
