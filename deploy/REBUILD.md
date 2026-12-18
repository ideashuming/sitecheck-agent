# SiteCheck agent 守护重建配方（云端环境更换后照此恢复）

服务单元源文件在本目录 `sitecheck-agent.service`（Restart=always、开机自启、日志追加到 `../logs/agent.log`，无密钥）。

重建步骤：
1. `cp deploy/sitecheck-agent.service /etc/systemd/system/`
2. `systemctl daemon-reload && systemctl enable --now sitecheck-agent.service`
3. 验证三层：`systemctl is-active sitecheck-agent.service` 为 active；`curl -s http://127.0.0.1:8001/` 有 JSON 响应；`tail logs/agent.log` 有 mailbox 连接成功记录（持续失败则重启一次，仍失败如实汇报）。
4. 证明重启路径：`systemctl restart sitecheck-agent.service` 后接口再次响应。
5. 重跑测试：`.venv/bin/python -m unittest discover -s tests`（25 项）。
6. 兜底：服务装不上时 `bash run_agent.sh` 拉起（无自启，仅临时）。
7. 每次修复后在 `../../hidden_files/liveness-ledger.md` 追加一行（时间、发现方式、原因、结果）。

守护任务：cron `sitecheck-agent-liveness-watch` 每 30 分钟检查至 2026-12-23（2026-12-17 张树明拍板加密；环境更换约每小时一次），12-23 运行后删除。
