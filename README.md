# WorkBuddy Auto Checkin

每天自动领取 WorkBuddy 每日签到积分的 Windows 小工具。基于客户端**本地命名管道 IPC** 实现，不模拟鼠标点击、不依赖屏幕状态，锁屏 / 息屏 / 最小化均可静默完成，单次执行约 1～2 秒。

> **English quick start:** Requires Windows + Python 3 + WorkBuddy desktop client (logged in once). Run `powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1`, then check `checkin.log`. Uninstall with `install.ps1 -Uninstall`.

---

## 特性

- **零 UI 依赖**：直接调用 WorkBuddy 客户端的本地 IPC 接口，不移动鼠标、不抢焦点、不怕弹窗遮挡。
- **双向认证握手**：使用客户端生成的 `ticket` 做 HMAC-SHA256 双向 Proof 校验，不硬编码任何账号凭据。
- **闭环核验**：先查签到状态 → 未签才领取 → 再查一次确认到账，避免漏签和重复请求。
- **自动自愈**：若 IPC 端点不存在，脚本会自动拉起 WorkBuddy 客户端并等待其就绪。
- **错过补签**：Windows 计划任务同时配置「每日定时」与「登录后 1 分钟补触发」，配合 `StartWhenAvailable`，关机错过时间开机后会补跑。
- **零第三方依赖**：核心脚本仅使用 Python 标准库，无需 pip install。

## 工作原理

```text
~/.workbuddy/wbipc/endpoint.json  ──读取──>  endpoint (\\.\pipe\wbipc-<hash>)
                                            ticket   (HMAC 密钥，本机动态生成)
                                                    │
                                                    ▼
  session_hello ──> session_challenge ──> session_prove ──> session_hello_ack
       │                  (双向 HMAC-SHA256 Proof 校验)
       ▼
  broker/GetPipe {"pipe": "wb.request"} ──> channel
       │
       ▼
  <channel>/http.fetch (JSON-RPC over Named Pipe, body_b64)
       ├─ POST /v2/billing/meter/checkin-activity-status   # 查今日是否已签
       ├─ POST /v2/billing/meter/daily-checkin             # 未签则领取
       └─ POST /v2/billing/meter/checkin-activity-status   # 复核到账
```

## 环境要求

| 项目 | 要求 |
|---|---|
| 操作系统 | Windows 10 / 11（命名管道 IPC 仅限 Windows） |
| Python | 3.8+（推荐 3.11，纯标准库） |
| WorkBuddy | 桌面客户端已安装并至少登录过一次（用于生成 `endpoint.json`） |
| 权限 | 普通用户权限即可，无需管理员 |

## 一键安装

把仓库克隆或下载到本机任意目录，在仓库根目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

安装脚本会自动完成：

1. 查找 `pythonw.exe`（PATH → `py` launcher → `%LOCALAPPDATA%\Programs\Python` → `C:\Program Files\Python*`）；
2. 检查 WorkBuddy 客户端与 IPC 端点是否存在，缺失时给出提示；
3. 注册名为 `WorkBuddy_AutoCheckin` 的计划任务：每天 **09:30** 执行 + 每次登录 **1 分钟后** 补触发；
4. 立即同步试跑一次并输出签到结果。

### 可选参数

```powershell
# 自定义每日执行时间
.\scripts\install.ps1 -Time "08:00"

# 指定 Python 路径（自动检测失败时）
.\scripts\install.ps1 -PythonPath "D:\Python311\pythonw.exe"

# 只要每日定时，不要登录补签
.\scripts\install.ps1 -NoLogonTrigger

# 跳过安装后的试跑
.\scripts\install.ps1 -SkipTest

# 修改任务名称
.\scripts\install.ps1 -TaskName "My_WorkBuddy_Checkin"

# 卸载计划任务（保留脚本和日志）
.\scripts\install.ps1 -Uninstall
# 或
.\scripts\uninstall.ps1
```

## 手动运行与排查

```bat
scripts\run_checkin.bat
```

或直接调用核心脚本：

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" .\src\wb_ipc_checkin.py
```

日志默认写入仓库根目录的 `checkin.log`，成功示例：

```text
[2026-12-30 09:30:01] [INFO] === WorkBuddy daily check-in started (native IPC) ===
[2026-12-30 09:30:01] [INFO] Handshake succeeded, RPC channel ready.
[2026-12-30 09:30:01] [INFO] Status: streak=70d, total_credits=7000, today_checked_in=False
[2026-12-30 09:30:01] [INFO] Not checked in yet, claiming (expected +100)...
[2026-12-30 09:30:02] [INFO] Claim succeeded: +100 credits, streak=71d
[2026-12-30 09:30:02] [INFO] Verified: streak=71d, total_credits=7100
```

### 命令行与环境变量

| 参数 / 环境变量 | 说明 |
|---|---|
| `--silent` / `--quiet` | 只写日志，不输出到控制台 |
| `--log-file PATH` | 指定日志文件路径 |
| `--endpoint-file PATH` / `WORKBUDDY_ENDPOINT_FILE` | 覆盖 `~/.workbuddy/wbipc/endpoint.json` |
| `--workbuddy-exe PATH` / `WORKBUDDY_EXE` | 覆盖客户端默认路径 `%LOCALAPPDATA%\Programs\WorkBuddy\WorkBuddy.exe` |
| `--no-launch` | 端点缺失时不自动拉起客户端，直接报错退出 |
| `--connect-timeout N` | 等待命名管道秒数，默认 8 |
| `--launch-timeout N` | 等待客户端启动秒数，默认 25 |

退出码：`0` 表示今日已签到或领取成功；`1` 表示执行失败（详见日志）。

## 签到记录证明（已脱敏）

`proof/` 目录收录了一份实际运行 71 天的签到记录证明（账号昵称与本地路径已脱敏）：

- [checkin-proof.png](./proof/checkin-proof.png) — 汇总图：连续签到 71 天、累计 7100 积分、自动领取成功 61 次及逐条明细
- [checkin-log-evidence.png](./proof/checkin-log-evidence.png) — 最近 3 次完整领取与复核的原始日志节选
- [checkin-records.txt](./proof/checkin-records.txt) — 61 条领取成功 + 61 条到账复核的原始日志摘录

![WorkBuddy 签到积分领取证明（已脱敏）](./proof/checkin-proof.png)

## 目录结构

```text
workbuddy-auto-checkin/
├── README.md
├── LICENSE
├── .gitignore
├── src/
│   └── wb_ipc_checkin.py      # 核心实现（仅标准库）
├── scripts/
│   ├── install.ps1            # 一键安装 / 卸载入口
│   ├── uninstall.ps1          # 移除计划任务
│   └── run_checkin.bat        # 手动运行排查
└── proof/                     # 脱敏后的签到记录证明
    ├── checkin-proof.png
    ├── checkin-log-evidence.png
    └── checkin-records.txt
```

## 从旧电脑迁移

1. 新电脑安装 WorkBuddy 并登录一次，确认 `~/.workbuddy/wbipc/endpoint.json` 已生成；
2. 安装 Python 3（或把已有 Python 路径传给 `-PythonPath`）；
3. 把仓库复制到新电脑任意目录，运行 `scripts\install.ps1`。

**不要复制旧电脑的 `endpoint.json`**：其中的管道名与 `ticket` 是客户端在本机动态生成的凭据，新电脑登录 WorkBuddy 后会自动生成自己的一份。签到积分和连续天数绑定的是**WorkBuddy 账号（云端）**，与电脑无关，迁移不会断签。

## 常见问题

**Q：电脑锁屏 / 息屏 / WorkBuddy 最小化时能跑吗？**
能。脚本不依赖窗口与屏幕，只要 WorkBuddy 客户端进程在运行（或能被自动拉起）即可。

**Q：09:30 时电脑关机了怎么办？**
计划任务开启了 `StartWhenAvailable`，开机后会补跑；另外登录 1 分钟后的触发器也会再核验一次，确保当天不漏签。

**Q：_workbuddy 客户端升级后失效了？**
本项目依赖客户端内部 IPC 协议（非公开 API）。客户端若调整管道路径、握手方式或接口地址，脚本可能报错，一般升级脚本即可适配；欢迎提 Issue / PR。

**Q：会不会重复领取积分？**
不会。领取前先查 `today_checked_in`，今日已签直接返回；领取后再查一次做闭环确认。

## 安全与合规说明

- `ticket` 是客户端本地 IPC 的认证凭据，位于用户目录 `~/.workbuddy/wbipc/endpoint.json`；本仓库**不会**读取并上传它，也请不要把该文件提交到 Git 或分享给他人。
- 本工具调用的是 WorkBuddy 客户端的本地内部接口，并非官方公开的自动化 SDK。使用请自行评估是否符合对应服务条款；如官方提供正式签到 API，建议优先使用官方方式。
- 本软件按 MIT 协议开源，按「原样」提供，不附带任何担保。

## License

[MIT](./LICENSE) © 2026 WorkBuddy Auto Checkin Contributors
