# 复查与续跑

使用 Python 3.9 以上版本、Git、curl 和已登录的 GitHub CLI。生成器仅依赖标准库，进程锁使用 POSIX 的 `fcntl`。若本机默认 Python 版本较早，在 macOS 上可以将下文的 `python3` 替换为 `/usr/bin/python3`。Git 身份仅在本仓库内设置。认证由 Git 和 gh 负责。

## 只读核对

```sh
python3 scripts/main.py plan --dry-run
python3 scripts/main.py preview --through 2019-12-31 --export
python3 -m unittest discover -s tests -q
python3 -m scripts.quality --start 2018-01-01 --end 2019-12-31 --check-files --check-history --run-examples
```

默认不会操作远端。`--export` 把预览写入忽略的 `.audit/preview/`。质量检查逐条比对生成内容和 Git 中的每个中间版本。`--run-examples` 执行生成器中的 Python 代码，仅用于已检查过的源码。统计中的短说明是人工抽查提示，短公式可以独立构成一题。

## 重新核查远端

```sh
python3 scripts/main.py verify-pilot
python3 scripts/main.py verify --through 2018-12-31
```

第二条核对指定年份截至该日的全部归档。后续仅需重查日历时可以附加 `--calendar-only`，它要求本地已存在匹配所有 SHA 的远程验收记录。核对会更新 `progress.json` 与 `docs/calendar/` 的快照，原始 API 数据只写到本地 `.audit/`。无归档提交的日期同样检查仓库贡献数，避免旧统计残留。

## 中断后恢复

1. 阅读 [progress.json](../progress.json) 的 `stage`、`last_successful_checkpoint`、`pending_dates` 和 `next_action`。对新克隆先核对已有提交。先前验收证据保存在本地，不随克隆分发。
2. 程序默认试算。月批必须已有真实试验通过的本地证据。确认原工作目录的作者、默认分支、远端及未提交文件无误后，使用 `python3 scripts/main.py monthly --through YYYY-MM-DD --apply --push`，将日期替换为有完整教材的月份终点。已归档小节从 Git 历史读取并跳过，日期按选题表计算。不要并行启动多个写入进程。
3. 遇到文件与已存内容不一致，先检查用户改动。中断发生在写入和提交之间时，程序只认同一笔事务的文件和摘要。遇到远端有新提交会停止，常规推送不会覆盖远端。
4. 退出码 3 表示公开日历或 API 有待核实的日期。等待刷新后只重查相关年份，避免重复提交。若旧日期与当前可达历史不同，参考 [GitHub 排查指南](https://docs.github.com/en/account-and-profile/how-tos/contribution-settings/troubleshooting-missing-contributions)。

环境变量包括 `START_DATE`、`END_DATE`、`TIMEZONE`、`GITHUB_USERNAME`、`GIT_AUTHOR_NAME`、`GIT_AUTHOR_EMAIL`、`REPOSITORY`、`DEFAULT_BRANCH`、`BATCH_SIZE`、`DRY_RUN`、`RESUME` 和 `AUTO_PUSH`。固定时区为 Asia/Shanghai。每月有完整性检查，`BATCH_SIZE` 是单月小节上限。日期配额和四档参考权重分别见 [选题表](../scripts/syllabus.py) 和 [配置](../scripts/config.py)。维护旧档案时保留既有的起点、身份与小节顺序。
