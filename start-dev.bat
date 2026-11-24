@echo off
chcp 65001 >nul
setlocal

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"

set "CHECK_ONLY=0"
if /i "%~1"=="--check" set "CHECK_ONLY=1"

echo ==================================================
echo   箱守（XiangShou）本地前后端一键启动脚本
echo ==================================================

if not exist "%ROOT_DIR%\backend\.venv\Scripts\python.exe" goto missing_venv
if not exist "%ROOT_DIR%\frontend\node_modules" goto missing_node

if exist "%ROOT_DIR%\backend\xiangshou.db" goto check_backend
if "%CHECK_ONLY%"=="1" goto warn_no_db

echo [INIT] 未检测到 backend\xiangshou.db，正在初始化演示数据...
pushd "%ROOT_DIR%\backend"
".\.venv\Scripts\python.exe" -m app.scripts.seed_demo
if errorlevel 1 goto seed_failed
popd
goto check_backend

:warn_no_db
echo [CHECK] 暂未检测到 backend\xiangshou.db，正式启动时会自动初始化演示数据。
goto check_backend

:check_backend
netstat -ano | findstr ":8000 " | findstr "LISTENING" >nul 2>nul
if %errorlevel%==0 goto backend_running
if "%CHECK_ONLY%"=="1" goto backend_free

echo [START] 正在新窗口启动后端 FastAPI 服务（:8000）...
start "XiangShou Backend (:8000)" /D "%ROOT_DIR%\backend" cmd /k ".\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
goto check_frontend

:backend_running
echo [OK] 后端服务（端口 8000）已在运行，跳过重复启动。
goto check_frontend

:backend_free
echo [CHECK] 后端端口 8000 空闲，环境检查通过。
goto check_frontend

:check_frontend
netstat -ano | findstr ":5173 " | findstr "LISTENING" >nul 2>nul
if %errorlevel%==0 goto frontend_running
if "%CHECK_ONLY%"=="1" goto frontend_free

echo [START] 正在新窗口启动前端 H5 预览服务（:5173）...
start "XiangShou Frontend H5 (:5173)" /D "%ROOT_DIR%\frontend" cmd /k "npm.cmd run dev:h5 -- --host 0.0.0.0 --port 5173"
goto summary

:frontend_running
echo [OK] 前端 H5 服务（端口 5173）已在运行，跳过重复启动。
goto summary

:frontend_free
echo [CHECK] 前端端口 5173 空闲，环境检查通过。
goto summary

:summary
echo.
echo --------------------------------------------------
echo   H5 预览地址 : http://127.0.0.1:5173
echo   后端 API    : http://127.0.0.1:8000
echo   接口文档    : http://127.0.0.1:8000/docs
echo   小程序导入  : %ROOT_DIR%\frontend\dist\build\mp-weixin
echo   演示账号    : admin / 123456（管理员）
echo                 member / 123456（普通成员）
echo --------------------------------------------------
if "%CHECK_ONLY%"=="1" exit /b 0
echo.
echo 提示：如需停止服务，直接关闭弹出的后端和前端命令行窗口即可。
pause
exit /b 0

:missing_venv
echo [ERROR] 未找到后端虚拟环境：%ROOT_DIR%\backend\.venv\Scripts\python.exe
echo         请先进入 backend 目录创建 .venv 并安装 requirements.txt 依赖。
if "%CHECK_ONLY%"=="1" exit /b 1
pause
exit /b 1

:missing_node
echo [ERROR] 未找到前端依赖目录：%ROOT_DIR%\frontend\node_modules
echo         请先进入 frontend 目录执行 npm.cmd install。
if "%CHECK_ONLY%"=="1" exit /b 1
pause
exit /b 1

:seed_failed
popd
echo [ERROR] 初始化演示数据库失败，请检查 backend\.env 与 Python 依赖。
if "%CHECK_ONLY%"=="1" exit /b 1
pause
exit /b 1
