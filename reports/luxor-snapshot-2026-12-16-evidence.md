# Luxor 快照模式实跑证据（2026-12-16，解法 B）

- 目标：https://www.yibaixun.com
- 模式：快照模式（主机抓取 HTML + robots/sitemap/llms + 状态码/耗时，Luxor 沙盒只分析，不抓站）
- 沙盒 session：01a27c59-2d0b-7569-8889-c4adda42a134
- 沙盒网络模式：SESSION_NETWORK_MODE_RESTRICTED（受限网络，证实沙盒内无法直抓普通网站，快照模式为必要解法）
- 预览链接：https://sitecheck-snapshot-report--fn3ss2.us.sb.luxor.sh （report.json/report.html 经此链接取回 HTTP 200；session 已终止，链接随 session 失效，报告文件已存档）
- 报告得分：总分 88（SEO 89 / AI 可见度 86），19/19 项全部检查（全量包）
- 计划来源：rule-based fallback (no LLM API key configured)（Nebius key 尚未接入，如实标注）
- 报告 execution 字段："Luxor sandbox (snapshot input mode: host fetched the site; sandbox analysed the snapshot)"
- 费用：GetSessionCost 返回 accruing、totalUsd 0（取回时尚未出账；12-15 直抓模式 session 花费约 $0.0055 可作量级参考）
- 报告文件：luxor-snapshot-20261216.json / .html / -summary.json（本目录）
- 主机抓取快照：页面 200（149,219 字节，耗时 1691ms），robots 200，sitemap 200（922,771 字节），llms 200（33,314 字节）
- 首次尝试 session 01a27c57-db69-7242-a628-339d31ca7a52 因预览 URL 提取脚本 bug 未取回报告，已终止；第二次运行成功，即本证据 session。

与 12-15 直抓模式对比：直抓模式沙盒内抓站不可达（overall 4），快照模式同引擎同检查全量跑通（overall 88）。联网模式（agent 主流程）不受影响，25 项测试全绿。
