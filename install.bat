@echo off
setlocal EnableExtensions

rem Clone or update the repository, then set up Windows development.
rem Usage: install.bat [--alpha] [--recreate] [--skip-apps] [--skip-git]

for %%I in ("%~dp0") do set "SCRIPT_DIR=%%~fI"
if "%SCRIPT_DIR:~-1%"=="\" if not "%SCRIPT_DIR:~3%"=="" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
set "INCLUDE_ALPHA=0"
set "SKIP_APPS=0"
set "SKIP_GIT=0"
set "RECREATE=0"

:parse_args
if "%~1"=="" goto :args_done
if /I "%~1"=="--alpha" set "INCLUDE_ALPHA=1"& shift& goto :parse_args
if /I "%~1"=="--skip-apps" set "SKIP_APPS=1"& shift& goto :parse_args
if /I "%~1"=="--skip-git" set "SKIP_GIT=1"& shift& goto :parse_args
if /I "%~1"=="--recreate" set "RECREATE=1"& shift& goto :parse_args
echo Unknown option: %~1
exit /b 1

:args_done
if not defined VNPY_REPO_URL set "VNPY_REPO_URL=https://github.com/superhigher/vnpy.git"
if not defined VNPY_BRANCH set "VNPY_BRANCH=dev"
if not defined VNPY_SOURCE_DIR set "VNPY_SOURCE_DIR=%SCRIPT_DIR%\vnpy"
if not defined VNPY_PYTHON set "VNPY_PYTHON=py -3.13"
if not defined PIP_INDEX_URL set "PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple"
if not defined PIP_EXTRA_INDEX_URL set "PIP_EXTRA_INDEX_URL=https://pypi.vnpy.com"

set "REPO_DIR=%SCRIPT_DIR%"
if not exist "%SCRIPT_DIR%\pyproject.toml" set "REPO_DIR=%VNPY_SOURCE_DIR%"
for %%I in ("%REPO_DIR%") do set "REPO_DIR=%%~fI"
if "%REPO_DIR:~-1%"=="\" if not "%REPO_DIR:~3%"=="" set "REPO_DIR=%REPO_DIR:~0,-1%"

if "%SKIP_GIT%"=="1" goto :git_ready
where git >nul 2>nul
if errorlevel 1 (
    echo Git was not found. Install Git from https://git-scm.com/download/win
    goto :error
)

if exist "%REPO_DIR%\pyproject.toml" goto :update_repo
if exist "%REPO_DIR%" (
    echo %REPO_DIR% exists but is not a vnpy checkout. Move it aside first.
    goto :error
)

echo Cloning %VNPY_REPO_URL% (branch %VNPY_BRANCH%)...
git clone --branch "%VNPY_BRANCH%" "%VNPY_REPO_URL%" "%REPO_DIR%"
if errorlevel 1 goto :error
goto :git_ready

:update_repo
echo Updating the existing checkout with git pull --ff-only...
git -C "%REPO_DIR%" rev-parse --is-inside-work-tree >nul 2>nul
if errorlevel 1 goto :error
git -C "%REPO_DIR%" pull --ff-only
if errorlevel 1 (
    echo Git pull failed. Local changes were not stashed, reset, or overwritten.
    goto :error
)

:git_ready
if not exist "%REPO_DIR%\pyproject.toml" (
    echo No vnpy checkout was found at %REPO_DIR%.
    goto :error
)

if "%SKIP_GIT%"=="1" goto :start_install
set "FORWARD_ARGS=--skip-git"
if "%INCLUDE_ALPHA%"=="1" set "FORWARD_ARGS=%FORWARD_ARGS% --alpha"
if "%SKIP_APPS%"=="1" set "FORWARD_ARGS=%FORWARD_ARGS% --skip-apps"
if "%RECREATE%"=="1" set "FORWARD_ARGS=%FORWARD_ARGS% --recreate"
call "%REPO_DIR%\install.bat" %FORWARD_ARGS%
exit /b %errorlevel%

:start_install
set "PROJECT_ROOT=%REPO_DIR%"
set "VENV_DIR=%PROJECT_ROOT%\.venv"
set "VENV_PYTHON=%VENV_DIR%\Scripts\python.exe"

echo Project: %PROJECT_ROOT%
echo Virtual environment: %VENV_DIR%

if "%RECREATE%"=="1" if exist "%VENV_DIR%" (
    echo Removing the existing .venv directory...
    rmdir /s /q "%VENV_DIR%"
    if errorlevel 1 goto :error
)

if exist "%VENV_PYTHON%" goto :venv_ready
if exist "%VENV_DIR%" (
    echo %VENV_DIR% exists but is not a Python virtual environment.
    echo Use --recreate or move it aside manually.
    goto :error
)

echo Checking Python 3.13...
%VNPY_PYTHON% -c "import struct, sys; assert sys.version_info[:2] == (3, 13), sys.version; assert struct.calcsize('P') == 8, '64-bit Python required'; print(sys.version)"
if errorlevel 1 (
    echo Python 3.13 x64 is required. Install it from https://www.python.org/downloads/
    echo You can also set VNPY_PYTHON=python before running this script.
    goto :error
)

echo Creating the virtual environment...
%VNPY_PYTHON% -m venv "%VENV_DIR%"
if errorlevel 1 goto :error

:venv_ready
"%VENV_PYTHON%" -c "import struct, sys; assert (3, 10) <= sys.version_info[:2] <= (3, 13), sys.version; assert struct.calcsize('P') == 8"
if errorlevel 1 goto :error

echo Ensuring pip is available...
"%VENV_PYTHON%" -m ensurepip --upgrade
if errorlevel 1 goto :error

echo Upgrading packaging tools...
"%VENV_PYTHON%" -m pip install --upgrade pip setuptools wheel
if errorlevel 1 goto :error

echo Installing TA-Lib...
"%VENV_PYTHON%" -m pip install "ta-lib>=0.6.4"
if errorlevel 1 goto :error

pushd "%PROJECT_ROOT%"
if "%INCLUDE_ALPHA%"=="1" (
    echo Installing vnpy with Alpha and development dependencies...
    "%VENV_PYTHON%" -m pip install --editable ".[alpha,dev]"
) else (
    echo Installing vnpy with development dependencies...
    "%VENV_PYTHON%" -m pip install --editable ".[dev]"
)
if errorlevel 1 (
    popd
    goto :error
)
popd

if "%SKIP_APPS%"=="1" goto :install_research
echo Installing CTP, CTA, backtester, data manager, and SQLite...
"%VENV_PYTHON%" -m pip install vnpy_ctp vnpy_ctastrategy vnpy_ctabacktester vnpy_datamanager vnpy_sqlite
if errorlevel 1 goto :error

:install_research
echo Installing research and test dependencies...
"%VENV_PYTHON%" -m pip install "polars>=1.26.0" "pyarrow>=19.0.1" "anthropic>=0.116.0" "pytest>=8.0.0" ruff mypy
if errorlevel 1 goto :error

echo Checking dependencies...
"%VENV_PYTHON%" -m pip check
if errorlevel 1 goto :error

echo Verifying editable source imports...
"%VENV_PYTHON%" -c "import vnpy; import vnpy.research; print(f'vnpy {vnpy.__version__}: {vnpy.__file__}')"
if errorlevel 1 goto :error

if "%SKIP_APPS%"=="1" goto :run_tests
"%VENV_PYTHON%" -c "from vnpy_ctp import CtpGateway; from vnpy_ctastrategy import CtaStrategyApp; from vnpy_ctabacktester import CtaBacktesterApp; from vnpy_datamanager import DataManagerApp; print('Trading application imports: OK')"
if errorlevel 1 goto :error

:run_tests
echo Running offline research tests...
"%VENV_PYTHON%" -m pytest "%PROJECT_ROOT%\tests\test_research.py" -q
if errorlevel 1 goto :error

if "%INCLUDE_ALPHA%"=="1" (
    echo Running offline Alpha tests...
    "%VENV_PYTHON%" -m pytest "%PROJECT_ROOT%\tests\alpha\test_dataproxy.py" -q
    if errorlevel 1 goto :error
)

echo.
echo Development environment is ready.
echo Activate: "%VENV_DIR%\Scripts\activate.bat"
echo Run GUI: "%VENV_PYTHON%" "%PROJECT_ROOT%\examples\veighna_trader\run.py"
echo Update later: run this script again (git pull is included).
exit /b 0

:error
echo.
echo Setup failed. Review the error above; no trading account or AI API was contacted.
exit /b 1
