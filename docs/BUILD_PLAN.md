# Merry Shipmas 构建计划 — SiteCheck 企业官网快速体检

提交截止：**2026-12-19（周六）10:00**（新加坡时间 = 北京时间），按较早口径准备，19 日上午 10 点前交完。

## 作品一句话
Paste your website URL and get an instant SEO + AI-visibility checkup with clear fix-it steps. Built for small businesses that want more inquiries from search and AI answers.

赛后用途：挂到易百讯官网/公众号做获客入口，报告页带「免费索取完整方案」询盘入口。作品以张树明个人名义提交，赛后工具归易百讯获客用，不冲突。

## 赛道组合（推荐，待拍板）
| 项 | 奖金 | 证据要求 | 我们的打法 |
|---|---|---|---|
| Fetch.ai 主赛道 | 1500 美元 | ASI:One 上可被雇用的 agent 链接 + 公开仓库 | uAgents chat protocol agent，用户在 ASI:One 发网址即得体检报告 |
| Luxor 加成 | 400 美元 | 真实 Luxor Sandbox 执行证据（仓库/线上链接可见） | 每次体检在 Luxor 沙盒里跑 sitecheck.py，保留 session 记录与报告 |
| Nebius 加成 | 1000 美元 | 视频走查证明真实调用 Nebius 模型端点 | Nebius Token Factory 生成通俗版修复计划，录屏展示请求与返回 |

备选：Open Build 只有 5 美元象征奖且要求真实付费/使用数据；Linq 2000 美元但要能发短信的号码+非美区 iMessage，门槛最高。不推荐。

## 已完成（2026-12-13 下午）
- Merry Shipmas 登录、Letter to Santa、Raven 头像完成；ASI:One 账号注册+邮箱验证+激活码激活完成，赛道简报已解锁（以应用内简报为准，与公开页有出入：Fetch.ai 1500 / Linq 2000 / Open Build 5 美元）。
- 原型 `sitecheck.py` 已可运行（纯标准库，沙盒免安装）：19 项检查分 SEO / AI 可见度两组评分，输出 JSON + HTML 报告，报告页带询盘入口。
- 本地夹具实测通过：植入的缺陷（图片缺 alt、sitemap 无 lastmod、无 FAQ schema）全部被正确检出，评分 76/100 与预期一致。
- `agent.py` 骨架完成：chat protocol 接入、网址提取、Luxor 沙盒执行、Nebius/ASI:One 双路 AI 计划生成（无 key 时规则摘要兜底）。
- 注：本机后台环境出站受限，易百讯官网的线上实测报告要在 Luxor 沙盒或浏览器里跑（领额度后第一件事）。

## 接入要点（已核实官方文档）
- **Fetch.ai / ASI:One**：`uagents>=0.25.5` + chat protocol（`uagents_core.contrib.protocols.chat`），agent 设 `mailbox=True, publish_agent_details=True` 才能在 ASI:One 被发现和对话；ASI:One API key 在 asi1.ai/dashboard/api-keys 创建；还需 Agentverse 账号连 mailbox。托管方式二选一：Agentverse 托管 agent（免自备服务器）或本地 agent + mailbox。推荐托管，省运维。
- **Nebius**：Token Factory 是 OpenAI 兼容接口，`base_url=https://api.tokenfactory.nebius.com/v1/`，模型从目录里选 Public 的（如 zai-org/GLM-5.4）。注意：有来源说开通 billing account 需要绑卡——若绑卡不方便，砍掉 Nebius 加成，AI 计划改走 ASI:One 模型，主赛道+Luxor 不受影响。
- **Luxor**：`luxor_ai` Python SDK 或 CLI（`luxor sandbox create/exec/read/terminate`），沙盒是隔离 Linux VM；`preview-url` 可把报告页变成可分享链接，正好当提交证据。250 美元额度：luxor.ai/events/merry-shipmas 注册+建首个 workspace 自动到账，免绑卡、先到先得——**要尽快领**。

## 排期（12-13 → 12-19）
- **12-13 晚（拍板后立刻）**：选赛道 Fetch.ai+Luxor+Nebius；领 Luxor 250 美元额度；创建 ASI:One API key + Agentverse 账号；沙盒里跑易百讯官网第一份真实报告。
- **12-14**：agent 托管上线，ASI:One 里能对话体检；Nebius key 接通（或决定砍掉）；公开仓库建好（GitHub，README+演示截图）。
- **12-15**：报告页美化+中文版摘要；用 3-5 个真实中小企业网站试跑，修误报；录 2 分钟演示视频初版。
- **12-16**：2/2/1 反馈门槛：给 2 个作品反馈、收 2 条反馈、按反馈改 1 处（英文模板已备在 onboarding 清单里）。这一步要张树明本人出面点几下，其余我代劳。
- **12-17**：演示视频定版（含 Nebius 调用走查段落）；提交材料齐套：agent 链接、仓库链接、视频、Luxor 执行证据。
- **12-18**：预提交演练，检查每个链接评委能打开；留一整天缓冲。
- **12-19 10:00 前**：正式提交（提前一天交完，不卡点）。

## 风险与兜底
- Nebius 绑卡卡住 → 砍加成，ASI:One 模型顶上，损失上限 1000 美元奖金池资格，主赛道不受影响。
- Agentverse 托管受限 → 本地 agent + mailbox 跑在云端，地址固定 seed 不变。
- 目标网站抓取被拦（反爬/SSL）→ 报告里明确标注「未能抓取」并给人工核查路径，不编造分数（原型已按此处理：抓不到就判不可达，不给假分）。
- 时间：张树明这阵子在休息调养，计划里需要他本人的只有三处：选赛道拍板、Luxor 注册点一下、2/2/1 反馈点几下；其余构建、测试、录屏、提交材料我全包。

## 文件清单
- `sitecheck.py` — 体检引擎（可运行）
- `agent.py` — ASI:One agent 骨架
- `reports/fixture.html` — 本地实测报告样例
- `reports/yibaixun.*` — 本机出站受限时的空跑记录（仅作痕迹，真实报告待沙盒跑）
- 本文件 — 计划与证据清单
