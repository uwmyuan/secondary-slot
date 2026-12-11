# Gurobi 求解 bigger2 问题的 PowerShell 脚本

Write-Host "==================================="
Write-Host "Gurobi 求解 bigger2 问题"
Write-Host "==================================="
Write-Host ""

# 设置 Gurobi 环境变量
$env:GUROBI_HOME = "C:\gurobi1201\win64"
$env:PATH = "$env:GUROBI_HOME\bin;" + $env:PATH
$env:GRB_LICENSE_FILE = "$env:GUROBI_HOME\gurobi.lic"

Write-Host "Gurobi 环境变量已设置:"
Write-Host "  GUROBI_HOME = $env:GUROBI_HOME"
Write-Host "  PATH 包含: $env:GUROBI_HOME\bin"
Write-Host ""

# 可能的 Python 路径
$PythonPaths = @(
    "C:\Users\admin\anaconda3\python.exe",
    "C:\Users\admin\anaconda3\envs\base\python.exe",
    "python"
)

Write-Host "尝试查找可用的 Python 环境..."
Write-Host ""

foreach ($PythonPath in $PythonPaths) {
    if (Test-Path $PythonPath) {
        Write-Host "找到 Python: $PythonPath"
        Write-Host "测试 gurobipy 和 pyomo..."
        
        try {
            $testResult = & $PythonPath -c "import gurobipy; import pyomo; print('gurobipy version:', gurobipy.gurobi.version()); print('pyomo version:', pyomo.version.version)" 2>&1
            
            if ($LASTEXITCODE -eq 0) {
                Write-Host $testResult
                Write-Host ""
                Write-Host "成功! 使用 $PythonPath 运行求解脚本..."
                Write-Host ""
                
                $solveScript = "C:\Users\admin\WorkBuddy\container\mod0610\exact\solve_bigger2.py"
                & $PythonPath $solveScript
                
                Write-Host ""
                Write-Host "求解完成!"
                exit 0
            }
        }
        catch {
            Write-Host "  此 Python 环境缺少必要的库"
        }
    }
}

Write-Host ""
Write-Host "错误: 无法找到安装了 gurobipy 和 pyomo 的 Python 环境"
Write-Host "请手动修改此脚本中的 PythonPaths 变量"
Write-Host ""
pause
exit 1
