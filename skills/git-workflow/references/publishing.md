# Git 规则维护

## 1. 一处维护

只在个人技能仓的 `skills/git-workflow` 改规则。成员操作见[团队说明](team.md)。[分发脚本](../scripts/publish_skill.py)从干净 main 的提交读取 8 个文件，生成独立线性历史。入口、三份分支与恢复文档、只读预检及其测试保留在 git-workflow 下。[成员工具](../scripts/team_skill.py)和团队说明分别放在根目录 team_skill.py、README.md。不复制宿主配置、其它技能、维护脚本或个人提交历史。

## 2. 同步

1. 上述文件有变化时，先从技能目录用 `python3 -X utf8 -B -m unittest discover -s tests` 验证。核对待发文件全文、引用、个人信息和目标授权，按宿主流程提交并验证。分发只从当前宿主执行一次。Windows PowerShell 改用 `py -3` 或 `& $py`。
2. 指定已确认的分发目标。当前仅本机 `$HOME/workspace/team-skills.git`，远端另行授权。首发需已核实的空裸仓且两次都加 `--initial`。日常运行以下命令先预览，核对 base、changed 与预期后在授权范围内执行第二条。无变化直接结束。

```sh
python3 -I -X utf8 -B scripts/publish_skill.py --remote "$HOME/workspace/team-skills.git"
python3 -I -X utf8 -B scripts/publish_skill.py --remote "$HOME/workspace/team-skills.git" --publish
```

3. 核实目标 main 与返回 commit 一致，再预览应为 unchanged。核清本机展示副本的来源、分支及干净状态后用 `git -C "$HOME/workspace/team-skills" pull --ff-only origin main` 更新。成员在下一次 Git 写操作前同步，不逐人拷贝。入口协议改动另验老客户端和旧项目的兼容性，不能静默替换项目规则。

## 3. 演练与恢复

- 在独立临时目录以本地裸仓模拟维护者和三名成员，按团队说明接入空白项目。先验首次安装、双入口、本人提交、负责人晋级及旧会话重读，再验断网、来源漂移、额外文件、分叉、冲突和恢复。确认成员项目未被同步改写。用 LF、CRLF 与中文空格路径复验，原生系统结果另记。
- 异常先回读目标。错误版本从维护源恢复已验证内容，追加修复提交再分发，保留线性历史。成员工具自身损坏时保留旧副本，从可信修复版本重新安装。迁往获批的团队仓时保留现有根和完整历史，核实成员只读后才切换，禁止另造同名根或强推。
