@echo off
chcp 65001 >nul
setlocal

set "ROOT_DIR=%~dp0"
if "%ROOT_DIR:~-1%"=="\" set "ROOT_DIR=%ROOT_DIR:~0,-1%"

set "CHECK_ONLY=0"
if /i "%~1"=="--check" set "CHECK_ONLY=1"

echo ==================================================
echo   箱守（XiangShou）本地前后端一键安装与启动脚本
echo ==================================================

rem ---------- 1. 检测系统 Python 与 Node.js ----------
set "SYS_PYTHON="
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if %errorlevel%==0 set "SYS_PYTHON=python"
if defined SYS_PYTHON goto check_node

py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if %errorlevel%==0 set "SYS_PYTHON=py -3"
if not defined SYS_PYTHON goto missing_python

:check_node
node -v >nul 2>nul
if errorlevel 1 goto missing_node_runtime
call npm.cmd -v >nul 2>nul
if errorlevel 1 goto missing_node_runtime

rem ---------- 2. 自动创建后端虚拟环境并安装依赖 ----------
if exist "%ROOT_DIR%\backend\.venv\Scripts\python.exe" goto check_py_deps
if "%CHECK_ONLY%"=="1" goto check_mode_no_venv

echo [INIT] 未检测到后端虚拟环境，正在创建 backend\.venv ...
%SYS_PYTHON% -m venv "%ROOT_DIR%\backend\.venv"
if errorlevel 1 goto venv_failed

:check_py_deps
"%ROOT_DIR%\backend\.venv\Scripts\python.exe" -c "import fastapi, uvicorn, sqlalchemy, pydantic_settings, jwt, bcrypt, apscheduler, openai, rapidfuzz" >nul 2>nul
if %errorlevel%==0 goto check_env
if "%CHECK_ONLY%"=="1" goto check_mode_no_pydeps

echo [INIT] 正在安装后端 Python 依赖（首次运行约需 30~60 秒）...
pushd "%ROOT_DIR%\backend"
".\.venv\Scripts\python.exe" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn
if not errorlevel 1 goto py_deps_ok
echo [WARN] 国内镜像安装失败，正在尝试官方 PyPI 源重试...
".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto pip_failed

:py_deps_ok
popd
goto check_env

:check_mode_no_venv
echo [CHECK] 暂未创建 backend\.venv，正式启动时将自动创建并安装 Python 依赖。
goto check_env

:check_mode_no_pydeps
echo [CHECK] backend\.venv 缺少部分依赖，正式启动时将自动补全安装。
goto check_env

rem ---------- 3. 自动生成 backend\.env（默认离线 mock 模式零配置可用） ----------
:check_env
if exist "%ROOT_DIR%\backend\.env" goto check_node_modules
if not exist "%ROOT_DIR%\backend\.env.example" goto check_node_modules
if "%CHECK_ONLY%"=="1" goto check_mode_no_env

echo [INIT] 未检测到 backend\.env，正在从 .env.example 生成默认配置（离线 mock 模式）...
copy /y "%ROOT_DIR%\backend\.env.example" "%ROOT_DIR%\backend\.env" >nul
goto check_node_modules

:check_mode_no_env
echo [CHECK] 暂未检测到 backend\.env，正式启动时将自动从 .env.example 复制生成。
goto check_node_modules

rem ---------- 4. 自动安装前端依赖 ----------
:check_node_modules
if exist "%ROOT_DIR%\frontend\node_modules\.bin\uni.cmd" goto check_db
if "%CHECK_ONLY%"=="1" goto check_mode_no_node

echo [INIT] 未检测到前端依赖，正在执行 npm install（首次运行约需 1~2 分钟）...
pushd "%ROOT_DIR%\frontend"
call npm.cmd install
if not errorlevel 1 goto node_deps_ok
echo [WARN] 默认源安装失败，正在尝试 npmmirror 国内镜像重试...
call npm.cmd install --registry=https://registry.npmmirror.com
if errorlevel 1 goto npm_failed

:node_deps_ok
popd
goto check_db

:check_mode_no_node
echo [CHECK] 暂未安装 frontend\node_modules，正式启动时将自动执行 npm install。
goto check_db

rem ---------- 5. 自动初始化演示数据库 ----------
:check_db
if exist "%ROOT_DIR%\backend\xiangshou.db" goto check_backend
if "%CHECK_ONLY%"=="1" goto warn_no_db

echo [INIT] 未检测到 backend\xiangshou.db，正在初始化演示数据与实拍图...
pushd "%ROOT_DIR%\backend"
".\.venv\Scripts\python.exe" -m app.scripts.seed_demo
if errorlevel 1 goto seed_failed
popd
goto check_backend

:warn_no_db
echo [CHECK] 暂未检测到 backend\xiangshou.db，正式启动时会自动初始化演示数据。
goto check_backend

rem ---------- 6. 启动后端与前端服务 ----------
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
echo   演示账号    : 13800138000 / admin  密码 123456（管理员）
echo                 13900139000 / member 密码 123456（普通成员）
echo --------------------------------------------------
if "%CHECK_ONLY%"=="1" exit /b 0
echo.
echo [INFO] 等待服务就绪后将自动打开浏览器预览...
timeout /t 4 /nobreak >nul
start "" "http://127.0.0.1:5173"
echo 提示：如需停止服务，直接关闭弹出的后端和前端命令行窗口即可。
pause
exit /b 0

rem ---------- 错误处理 ----------
:missing_python
echo [ERROR] 未检测到 Python 3.10+ 运行环境！
echo         请先安装 Python 3.11+（安装时请勾选 "Add python.exe to PATH"）：
echo         https://www.python.org/downloads/
if "%CHECK_ONLY%"=="1" exit /b 1
pause
exit /b 1

:missing_node_runtime
echo [ERROR] 未检测到 Node.js / npm 运行环境！
echo         请先安装 Node.js 18+ LTS 版本：
echo         https://nodejs.org/
if "%CHECK_ONLY%"=="1" exit /b 1
pause
exit /b 1

:venv_failed
echo [ERROR] 创建 Python 虚拟环境 backend\.venv 失败，请检查 Python 安装是否完整。
if "%CHECK_ONLY%"=="1" exit /b 1
pause
exit /b 1

:pip_failed
popd
echo [ERROR] 安装后端 Python 依赖失败，请检查网络连接后重试。
if "%CHECK_ONLY%"=="1" exit /b 1
pause
exit /b 1

:npm_failed
popd
echo [ERROR] 安装前端 npm 依赖失败，请检查网络连接后重试。
if "%CHECK_ONLY%"=="1" exit /b 1
pause
exit /b 1

:seed_failed
popd
echo [ERROR] 初始化演示数据库失败，请检查 backend\.env 与 Python 依赖。
if "%CHECK_ONLY%"=="1" exit /b 1
pause
exit /b 1
