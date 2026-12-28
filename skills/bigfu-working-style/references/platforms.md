# 全局规则与技能的跨平台检查

## 1. 选择入口

- 先查真实宿主、操作系统、CPU、当前 Shell 和工作目录。用配置根解析技能相对路径，Codex 先核 `CODEX_HOME`，未设置时用用户目录下的 `.codex`。不固定用户名、盘符、插件版本或其它主机的安装路径。Windows 原生、Git Bash、WSL 分开核对命令、路径和设备归属。
- macOS、Linux 按当前 Shell 用 `command -v` 查工具，Python 示例先验证 `python3 -X utf8 -B -c 'import sys; print(sys.executable, sys.version)'`。路径用双引号，保留 POSIX 入口、执行位与 LF。区分 BSD/GNU 工具差异。Windows 优先 PowerShell 7，用 `Get-Command -CommandType Application` 和 `& $exe @arguments`，文件用 `-LiteralPath`。命令示例里的占位符先换为实际值。
- Python 先用项目已选解释器，其次查已安装运行时。核版本及本次依赖，避免商店占位程序。下面在独立 PowerShell 会话运行，后续示例的 `$py` 均指已核实的解释器，`python3 ...` 对应用 `& $py -X utf8 -B ...`。不永久改 PATH、系统编码或全局包。

```powershell
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$requires = @()  # 按任务填写模块名，如 @('yaml', 'PIL')
$candidates = @(
    if ($env:VIRTUAL_ENV) { Join-Path $env:VIRTUAL_ENV 'Scripts/python.exe' }
    if ($env:CONDA_PREFIX) { Join-Path $env:CONDA_PREFIX 'python.exe' }
    Get-Command python.exe,python3.exe,python3.*.exe -CommandType Application -All -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notmatch '[\\/]Microsoft[\\/]WindowsApps[\\/]' } |
        Select-Object -ExpandProperty Source
    Join-Path $HOME '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
)
$py = $null
foreach ($candidate in $candidates) {
    if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
    & $candidate -X utf8 -B -c 'import sys,importlib.util; sys.exit(sys.version_info < (3,9) or not all(importlib.util.find_spec(m) for m in sys.argv[1:]))' @requires
    if ($LASTEXITCODE -eq 0) { $py = $candidate; break }
}
if (-not $py) { throw '核对已有 Python 3.9+、模块及 py -3 的实际路径' }
& $py -X utf8 -B -c 'import sys; print(sys.executable, sys.version)'
```

按任务对同一解释器运行 `-c 'import yaml'`（技能清单、游戏契约、CMSIS 锁）、`-c 'from PIL import Image'`（图片）或两者。素材需 Python 3.10+，版本见其入口。缺包先查其他现有解释器，再按授权用独立环境。选段、Git 预检不要求 PyYAML。预算另核[离线词表](regression.md)。文档比对先核 Pandoc 3。AOCI 先用 `Get-Command aoci -CommandType Application` 或 `command -v aoci`，再核用户目录下的 `.local/bin` 及实际后缀。

## 2. Shell 与 Git

- Windows 不照抄前置环境赋值、反斜杠续行、`<` 重定向或 Unix 工具选项。用进程内环境、参数数组和 UTF-8 管道。Bash 用 `VAR=value command`。临时变量在子进程内设置，或在 `finally` 中恢复存在性与原值。原生程序核退出码与结果。批处理有二次解释风险，复杂参数用原生程序和脚本入口。
- 汇报在技能目录执行。macOS、Linux 用 `sh scripts/check-final-report.sh "$project" -`，标准输入为草稿，需 Perl、awk、grep、find、mktemp。Windows 复用 Git for Windows 的 Bash 和配套工具。下面的 `$project` 是项目绝对路径，`$draft` 是完整草稿字符串。

```powershell
$bash = Get-Command git.exe -CommandType Application -All -ErrorAction Stop |
    ForEach-Object { Join-Path (Split-Path -Parent (Split-Path -Parent $_.Source)) 'bin/bash.exe' } |
    Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
    Select-Object -First 1
if (!$bash) { throw '核实 Git Bash 的实际安装目录，未找到则手核' }
$draft | & $bash --noprofile --norc -c 'export PATH=/usr/bin:$PATH; exec sh scripts/check-final-report.sh "$1" -' check ($project -replace '\\','/')
if ($LASTEXITCODE -ne 0) { throw '检查诊断，修正草稿后复测' }
```

- Git 报所有权异常时停止当前写入，核对实际根、所有者、远端及授权。仅已确认可信的单个仓库可用 `git -c "safe.directory=$root" -C "$root" status -sb`。需运行调用 Git 的脚本时在独立子进程追加同一条 `GIT_CONFIG_COUNT`、`GIT_CONFIG_KEY_n`、`GIT_CONFIG_VALUE_n` 配置，保留原有项。Windows 根用绝对路径和正斜杠。不得自动信任、通配放行或永久更改全局设置。本机专用命令授权只留本机，勿传播到共享模板。

## 3. 更新验收

1. 对照三端既有调用方，核大小写、盘符与分隔符、中文和空格、参数边界、UTF-8、LF/CRLF、可执行位、符号链接及 Windows 目录联接。清单与归档按契约使用相对路径。禁止链接越界。对平台专有工具说明原生入口、必要依赖及不可用时的处理。
2. 核启动与退出行为。Windows 用 `Get-NetTCPConnection` 和 `Get-CimInstance Win32_Process`，macOS、Linux 用可用的 `lsof`、`ss` 和 `ps`。按 PID、启动时间、可执行文件及父子关系确认归属。优先正常退出，只清理本次独占进程，复查子进程和端口。
3. 对本次改动至少跑一个成功例和一个边界或失败例，核副作用。对照宿主入口和引用，复测[技能回归](regression.md)及受影响的测试。每端分别记录环境、命令或用例、结果和缺口。语法检查、模拟路径及 Git Bash 不能代替原生系统实测。

在仓库根运行 `python3 -X utf8 -B -m unittest discover -s skills/bigfu-working-style/tests -p test_check_skills.py -v`，PowerShell 用 `& $py -X utf8 -B -m unittest discover -s skills/bigfu-working-style/tests -p test_check_skills.py -v`。其中 `PlatformTests` 核对两个宿主入口的三端要求、个人路径和 Shell 换行。脚本实测另按本次变更执行。
