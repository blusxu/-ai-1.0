@echo off
chcp 65001 >nul
cd /d "D:\社区智能体"

echo 正在启动社区AI网格助手...
echo.

REM 检查Python是否可用
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到Python，请确认已安装Python并添加到系统PATH
    echo 下载地址：https://www.python.org/downloads/
    pause
    exit /b 1
)

REM 启动程序（pythonw不会显示命令行窗口）
start "" pythonw main.py

REM 等2秒看是否闪退
timeout /t 2 /nobreak >nul

echo 如果窗口没有弹出，可能是以下原因：
echo 1. 缺少依赖 → 运行: pip install -r requirements.txt
echo 2. API Key未配置 → 在设置页填写
echo.
pause
