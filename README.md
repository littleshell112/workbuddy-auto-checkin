# WorkBuddy 每日积分自动签到（Windows 本地 IPC 版）

![License](https://img.shields.io/badge/License-MIT-green.svg)
![Python](https://img.shields.io/badge/Python-3.8%2B-blue.svg)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6.svg)
![Dependencies](https://img.shields.io/badge/Dependencies-Zero%20(Stdlib%20Only)-brightgreen.svg)

每天自动帮你领取 **WorkBuddy（腾讯 AI 编程 / 办公助手）** 每日签到积分的 Windows 静默工具。

与传统抓取或解密本地 Token 的脚本不同，本项目直接走 WorkBuddy 客户端原生的**本地命名管道 IPC + HMAC-SHA256 双向认证**——**不模拟鼠标点击、不抓包、不读取也不存储任何账号凭据**，锁屏 / 息屏 / 最小化均可静默完成，单次执行约 1～2 秒。

> **用大白话说为什么更安全**：这个脚本只跟你自己电脑里已登录的 WorkBuddy 客户端“内部传话”，不碰账号密码、不提取 Token、不联网上传任何信息，删掉文件夹就彻底干净。

## 实测运行效果（连续稳定运行 71 天）

自 2026-10 以来长期稳定运行实测（含少量早期手动/跨设备签到日），每次 09:30 准时静默触发，1～2 秒完成「查状态 → 领取 +100 积分 → 二次复核到账」全闭环：

![WorkBuddy 原生 IPC 自动签到执行日志](./docs/images/checkin-log.png)

<details>
<summary>点击展开：连续 71 天 / 累计 7100 积分长期运行汇总明细（已脱敏）</summary>

![WorkBuddy 每日签到 71 天累计 7100 积分汇总明细](./docs/images/checkin-summary-71d.jpg)

</details>

## 为什么选择本地 IPC 方案？

WorkBuddy 5.8.3+ 客户端对本地 `accessToken` 做了加密，传统读取明文或抓取 Token 的方案容易失效且存在凭据泄露风险。本项目的差异化优势如下：

| 对比维度 | 本项目（本地 IPC 双向认证） | 传统抓取 / 解密 Token 方案 | WorkBuddy 内置自动化 |
| :--- | :--- | :--- | :--- |
| **账号安全** | **不读取 / 不存储 / 不解密 Token** | 需提取或解密 `accessToken` | 依赖客户端会话 |
| **客户端升级适配** | **原生本地 IPC 握手，免抓包** | 加密规则变更后易失效或需重新抓包 | 随客户端更新 |
| **依赖与成本** | **纯 Python 标准库、0 AI 积分消耗** | 常需第三方依赖或外部面板 | 每次执行消耗 AI 模型调用 |
| **静默与自愈** | 锁屏运行 + 自动拉起客户端 + 闭环复核 | 依赖后台常驻或手动保活 | 依赖客户端前台状态 |

## 核心特性

- **零 UI 依赖**：直接调用本地 IPC 接口，不移动鼠标、不抢前台焦点、不怕弹窗遮挡。
- **双向认证握手**：读取 `~/.workbuddy/wbipc/endpoint.json` 动态生成的 ticket 做 HMAC-SHA256 双向 Proof 校验，零硬编码凭据。
- **闭环核验**：先查签到状态（`/v2/billing/meter/checkin-activity-status`）→ 未签才领取（`/v2/billing/meter/daily-checkin`）→ 再查一次确认到账，幂等防重复。
- **自动自愈**：如果 IPC 端点未就绪，自动拉起 WorkBuddy 客户端并等待就绪后再执行。
- **错过补签**：Windows 计划任务自动配置「每日定时（默认 09:30）」+「登录后 1 分钟补触发」+ `StartWhenAvailable`，关机错过也会在下次开机自动补领。
- **零第三方依赖**：核心脚本 `src/wb_ipc_checkin.py` 仅使用 Python 标准库，无需 `pip install`。

## 环境要求

- **操作系统**：Windows 10 / 11（普通用户权限即可，无需管理员权限）
- **Python**：Python 3.8+（推荐 3.11+）
- **客户端**：已安装并至少登录过一次 WorkBuddy 桌面客户端

## 快速开始（3 种方式任选其一）

### 方式一：一句话让 AI 助手帮你装好（推荐）

直接把下面这句话发给 **WorkBuddy**、Claude Code、Cursor 或任意支持终端的 AI 助手，它会自动克隆、配置定时任务并跑完首次验证：

```text
请克隆 https://github.com/littleshell112/workbuddy-auto-checkin，阅读 README.md 后帮我运行 scripts/install.ps1 完成 Windows 每日自动签到计划任务配置，并执行一次签到验证告诉我结果。
```

### 方式二：免 Git 下载 ZIP 安装（适合未安装 Git 的用户）

1. 在本仓库右侧 **Releases** 下载最新压缩包（或点击绿色 `Code` → `Download ZIP`），解压到本地固定目录（例如 `D:\Tools\workbuddy-auto-checkin`，安装后请勿删除该文件夹）。
2. 在解压后的文件夹空白处按住 `Shift` + 右键 → 打开终端/PowerShell，运行：
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
   ```
3. 如需手动运行排查，直接双击 `scripts\run_checkin.bat`；如需卸载计划任务，运行 `powershell -ExecutionPolicy Bypass -File .\scripts\uninstall.ps1`。

### 方式三：命令行安装（支持自定义参数）

```powershell
git clone https://github.com/littleshell112/workbuddy-auto-checkin.git
cd workbuddy-auto-checkin

# 默认安装（每天 09:30 自动签到 + 登录后 1 分钟补签 + 立即跑一次测试）
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

**常用自定义参数：**

| 参数 | 说明 | 示例 |
| :--- | :--- | :--- |
| `-Time` | 修改每日签到时间（24 小时制） | `-Time "08:30"` |
| `-PythonPath` | 手动指定 `python.exe` 路径 | `-PythonPath "C:\Python311\python.exe"` |
| `-NoLogonTrigger` | 关闭「开机登录后补触发」 | `-NoLogonTrigger` |
| `-SkipTest` | 安装后不立即执行首次签到测试 | `-SkipTest` |
| `-TaskName` | 自定义 Windows 计划任务名称 | `-TaskName "MyWorkBuddyCheckin"` |
| `-Uninstall` | 卸载并移除计划任务 | `-Uninstall` |

**手动运行排查 / 卸载：**

```powershell
# 手动触发一次并查看实时输出
.\scripts\run_checkin.bat

# 卸载计划任务
powershell -ExecutionPolicy Bypass -File .\scripts\uninstall.ps1
```

## 目录结构

```text
workbuddy-auto-checkin/
├── README.md
├── LICENSE
├── .gitignore
├── src/
│   └── wb_ipc_checkin.py        # 核心实现（仅 Python 标准库）
└── scripts/
    ├── install.ps1              # 安装 / 卸载 PowerShell 入口
    ├── uninstall.ps1            # 移除计划任务
    └── run_checkin.bat          # 手动运行排查
```

## 常见报错 3 秒自查（FAQ）

| 现象 / 报错 | 原因 | 解决方法 |
| :--- | :--- | :--- |
| 提示找不到 `python` | 本机未安装 Python 或未加入 `PATH` | 从 Microsoft Store 安装 Python 3.11+，或在 `install.ps1` 中通过 `-PythonPath` 指定路径 |
| 找不到 `endpoint.json` 或一直等待就绪 | WorkBuddy 未安装或尚未登录过 | 手动打开 WorkBuddy 完成一次登录，保持默认安装路径后重试 `scripts\run_checkin.bat` |
| PowerShell 提示「禁止运行脚本」 | Windows 默认执行策略拦截 | 在命令中加上 `-ExecutionPolicy Bypass`（如上文方式二/三所示） |
| 文件夹移动或删除后不再自动签到 | Windows 计划任务指向原解压路径 | 移动文件夹后重新执行一次 `scripts\install.ps1` 即可更新路径 |
| 提示今日已签到 | 幂等保护正常生效 | 说明当天积分已到账，无需额外操作 |

## 安全说明与免责声明

- **纯本地零外传**：脚本仅通过本机命名管道与已登录的 WorkBuddy 客户端通信，不向任何第三方服务器发送数据，不读取、不打印、不存储账号密码或 Token。
- **使用边界**：建议仅用于个人单账号日常自动签到，请勿用于多账号批量脚本以规避平台风控。
- **非官方声明**：本项目为独立开源工具（MIT License），与腾讯及 WorkBuddy 官方无任何隶属或合作关系，接口或活动规则若随版本调整请以官方为准。

## 相关开源项目

如果你也在重度使用 WorkBuddy / Claude Code / Cursor / Codex，欢迎顺手看看我的另外两个开源项目：

- [**enterprise-agent-skills**](https://github.com/littleshell112/enterprise-agent-skills) — 面向国内政企售前、招投标与项目交付的 14 个开箱即用 Agent Skills（含防废标审查、标准 Word 自动排版与目录、PPT 策划、测试验收报告等，可直接导入 WorkBuddy）。
- [**MemDock**](https://github.com/littleshell112/MemDock) — 本地优先的 Markdown 跨工具记忆层（MCP），已原生支持 WorkBuddy，零 Docker、零 Git 污染、内置写前密钥防泄露拦截。
