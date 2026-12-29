# 团队 Git 协作

每人安装一次，每个项目由负责人接入一次。以后直接说“提交我的改动”或“把我的分支合入 dev”。助手在 Git 写操作前检查规则版本。查本地状态和历史可离线。

## 1. 成员安装

把以下话和负责人提供的可信地址、完整版本号交给助手即可。

> 请从我指定的团队仓库安装 Git 规则。先核对来源和提交，再按 README 第 1 节安装并报告版本。保留已有配置，不改业务项目。

需要 Git 和 Python 3.9+ 标准库。来源应由维护者控制，其他成员只读。本文中的占位符须替换。首次安装前确认目录不存在，来源可用本地裸仓绝对路径或已授权的 SSH、HTTPS 地址。不要在地址里填凭据。

macOS、Linux、Windows PowerShell 通用。逐条确认成功，在执行任何仓内脚本前，独立比对地址、完整提交号，确认工作树干净。已有安装直接用第 3 节。

```text
git clone --branch main --single-branch --no-tags "<可信来源>" "$HOME/.team-skills"
git -C "$HOME/.team-skills" remote get-url origin
git -C "$HOME/.team-skills" rev-parse HEAD
git -C "$HOME/.team-skills" status --porcelain
```

macOS、Linux 用下列命令。Windows PowerShell 将后续命令开头的 `python3` 换成 `py -3` 或 `& $py`（已核实的解释器路径）。核对退出码和返回的 commit。

```sh
python3 -I -X utf8 -B "$HOME/.team-skills/team_skill.py" install
```

## 2. 负责人接入

先核对项目授权、现有指令和干净工作树。多人项目运行下列命令，明确单人直用 dev 时仅在接入时加 `--solo`。成员不能临时切换协作模式。

```sh
python3 -I -X utf8 -B "$HOME/.team-skills/team_skill.py" bind --repo "<项目根目录>"
```

检查 changed 列出的改动。AGENTS.md、CLAUDE.md 各加入口，`.agents/skills` 与 `.claude/skills` 下各有同一份 `team-git-workflow/SKILL.md`，只标明规则来源、协作模式和使用方法。按项目流程审查并提交这四个文件。脚本不暂存、不提交。其他成员正常拉取项目后开新会话，确认项目入口可见且未被覆盖。分支未接入时先补齐入口。

## 3. 日常更新与异常

- 助手按项目入口执行 `sync`，核对 root 并读取返回的 entry。每次写前用 `check` 传入实际读过的 commit，自动检查来源、快进更新并核对两个入口。相同版本复用已读规则。无人操作时没有定时任务。
- `commit`、正合 `merge`、`push` 复用 `git-workflow/references/branches.md` 的参数与预检，结果在 preflight 内。上线用 `--record` 传测试单原行。其他 Git 写操作才用 `write`，只核规则版本和项目入口。脚本不会执行项目提交、合并或推送。
- 退出 3 表示规则变化。重读后重新判断并复检，不直接替换提交号。其他非零停止写入，保留现场。先检查网络、权限、并发、来源和改动。规则目录分叉或来源改变时交维护者复核，保留原目录后重新安装，不强制覆盖。
- 运行中的助手不会自动遗忘旧指令。接入方式变化或无法确认加载版本时开新会话。预检不证明身份、实际 pull、测试结论或发布授权，也不能阻止绕开助手的操作。
