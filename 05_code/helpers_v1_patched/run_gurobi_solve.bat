@echo off
echo ===================================
echo Gurobi 求解 bigger2 问题
echo ===================================
echo.

REM 设置Gurobi环境变量
set GUROBI_HOME=C:\gurobi1201\win64
set PATH=%GUROBI_HOME%\bin;%PATH%
set GRB_LICENSE_FILE=%GUROBI_HOME%\gurobi.lic

echo Gurobi 环境变量已设置:
echo   GUROBI_HOME=%GUROBI_HOME%
echo   PATH 包含: %GUROBI_HOME%\bin
echo.

REM 尝试使用多个可能的 Python 路径
set PYTHON_PATHS=C:\Users\admin\anaconda3\python.exe;C:\Users\admin\anaconda3\envs\base\python.exe;python

echo 尝试查找可用的 Python 环境...
echo.

for %%P in (%PYTHON_PATHS%) do (
    if exist %%P (
        echo 找到 Python: %%P
        echo 测试 gurobipy 和 pyomo...
        %%P -c "import gurobipy; import pyomo; print('gurobipy version:', gurobipy.gurobi.version()); print('pyomo version:', pyomo.version.version)"
        if not errorlevel 1 (
            echo.
            echo 成功! 使用 %%P 运行求解脚本...
            echo.
            %%P "C:\Users\admin\WorkBuddy\container\mod0610\exact\solve_bigger2.py"
            goto :success
        )
    )
)

echo.
echo 错误: 无法找到安装了 gurobipy 和 pyomo 的 Python 环境
echo 请手动修改此批处理文件中的 PYTHON_PATHS 变量
echo.
pause
exit /b 1

:success
echo.
echo 求解完成!
pause
