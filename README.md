# Anno 1800 on CrossOver — Ubisoft Connect Game-Starter Bypass
# 纪元 1800 在 CrossOver 下 — Ubisoft Connect 启动链绕过补丁

Fixes the endless **"正在将成就同步到云端"** spinner / **"无法同步成就"** dialog when launching the Steam edition of **Anno 1800** from **CrossOver (Wine)** on an Apple Silicon Mac. The game never starts, Steam says "running", and the launcher log goes silent with no crash. This patch does **not** modify Wine, the game files, or the Ubisoft Connect installation: it launches the desktop-mode client with a CEF DevTools port and clicks the real "开始游戏" button, taking the internal launch path that never needs the broken game-starter named pipe.

修复 Steam 版《纪元 1800》在 Apple Silicon Mac 的 **CrossOver（Wine）** 下启动时无限卡在 **「正在将成就同步到云端」** 转圈或 **「无法同步成就」** 弹窗、游戏始终不出现的问题。补丁**不改 Wine、不改游戏文件、不改 Ubisoft Connect 安装目录**：改用 `-upc_desktop_mode` 启动客户端并打开 CEF DevTools 端口，通过 CDP 点击界面上真正的「开始游戏」按钮，走不经过损坏管道的内部启动路径。

![无法同步成就弹窗](assets/achievements-sync-hang.png)

> 完整取证链与排除过程见 [docs/排查复盘.md](docs/排查复盘.md)，逐步操作见 [docs/操作指引.md](docs/操作指引.md)。

---

## Affected & tested environment / 会出现该问题的配置环境

| Item / 项目 | Value / 值 |
|---|---|
| Machine / 机型 | Apple Silicon Mac（实测 Mac mini，`deviceName=MAC-MINI`） |
| CrossOver | **26.3**（Wine 26.3），bottle 名 **`Steam`** |
| Game / 游戏 | **Anno 1800**，Steam 版（AppID **916440**），可装在内置或外置盘；实测 `/Volumes/Lexar-512G/GAMES/steamapps/common/Anno 1800`（约 95 GB） |
| Ubisoft Connect | **175.4.13459**（`Exe version`，Built Dec 4 2026）；旧版 **151.2.11050** 同样复现，且服务端会强制升级回新版本 |
| Trigger / 触发方式 | 从 **Steam 库点「开始游戏」** → 三段式启动链 → 32 位 `UbisoftGameLauncher.exe -gamelauncher_wait_handle` |
| Symptom / 现象 | 成就同步转圈 / 「无法同步成就」（取消 / 跳过 / 重试），点「跳过」也进不去；`launcher_log.txt` 静默、无超时、无崩溃报告 |
| Root cause / 根因 | `UplayService ↔ upc.exe` 命名管道 overlapped I/O 在 Wine 下 `ERROR_BROKEN_PIPE (109)`，game starter 的 `StartReq` 首帧发不出去 |
| Result / 结果 | 补丁后 `Game with process id 4600 connected` / `product id 4554` / `API version: 2.10.1`，游戏正常启动并持续运行 |
| Not fixed / 未修复 | Wine 本身的 overlapped 命名管道 I/O；Steam 库按钮仍会走进坏链，须改用本补丁入口 |

**谁会遇到**：macOS + CrossOver 26.x + Steam 版 Anno 1800（或任何依赖 `-upc_game_starter` / `-gamelauncher_wait_handle` 链的 Ubisoft Connect 游戏）+ 13459 客户端，且从 Steam 启动。与是否装 UplayR2Unlocker、游戏装在哪个盘、是否登录、成就队列是否干净**均无关**。

---

## English

### Requirements

- macOS on Apple Silicon, CrossOver 26.x with a bottle containing Ubisoft Connect (default `Steam`)
- Steam edition of Anno 1800 installed and its Ubisoft Connect account **already signed in** (ticket / platform Steam)
- Python 3 (system `/usr/bin/python3` is fine) — **no third-party packages**
- `libcef.dll` shipped with Ubisoft Connect must support DevTools (verified in `175.4.13459`, CEF Chrome/135.0.7049.85)
- Game and Steam not in the middle of an update; the patch kills stuck game-starter processes on start

### Install

1. `git clone https://github.com/huanhui109/anno1800-crossover-uc-fix.git` (or `Code → Download ZIP`)
2. Double-click **`install.command`** — it runs an environment self-test and optionally puts a launcher symlink on the Desktop.
3. Double-click **`启动Anno1800.command`** (or the Desktop entry) **instead of the Steam library button**.

Terminal equivalent, with optional overrides:

```bash
./install.command --desktop            # non-interactive desktop entry
python3 src/anno1800_uc_fix.py --check  # paths self-test, changes nothing
python3 src/anno1800_uc_fix.py --dry-run
python3 src/anno1800_uc_fix.py --verbose
```

Environment variables: `UC_BOTTLE` (full bottle path), `CX_BOTTLE` (bottle name, default `Steam`), `UC_WINE`, `UC_CDP_PORT` (default `9222`), `UC_GAME_NAME` (default `Anno 1800`). `settings.yaml` is auto-discovered under `drive_c/users/*/AppData/Local/Ubisoft Game Launcher/`.

### Uninstall

Double-click **`uninstall.command`**: removes the Desktop symlink and restores `user.offline: false` in `settings.yaml` (with a timestamped backup). It does **not** quit a running game and does **not** uninstall Ubisoft Connect. To go back to the original (hanging) path, just launch from Steam again.

### What it fixes (technical summary)

Steam's three-stage launch chain is: placeholder `Anno1800.exe -uplay_steam_mode` → `UbisoftGameLauncher.exe -gamelauncher_wait_handle … -upc_exe_path …` → real `Anno1800.exe … /devicetype DX12`. The 32-bit launcher embeds a `game_starter.proto` protocol (`StartReq` / `StartGrantedRsp` / `PipeProtoBufHandler` / `\\.\pipe\` / `SteamProofOfPurchase`). It must send the first `StartReq` frame over a named pipe. Under Wine's overlapped I/O, `UplayService` logs `PolledPipeSocket.cpp (311/360) … code: 109` (`ERROR_BROKEN_PIPE`) in the **same second** the client logs `UplayServicePipeHandler.cpp (223) Accepted connection`; the pair repeats every ~5 s forever. `upc.exe` never receives the frame, so `PlayGame.cpp (1606) Gamestarter must be initialized before game can be launched` waits without timeout — the achievements spinner is only the waiting UI.

The desktop-mode client (`-upc_desktop_mode`) uses its internal launch path and never needs `GameStartPipe` / the wait handle. Proof: even in desktop mode `PlayGame.cpp (1606)` is logged once at 09:54:49, but the Uplay API handshake completes 5 s later — so that line is **not** fatal outside the broken chain.

Five steps (see `src/anno1800_uc_fix.py`):

1. Kill stuck `-gamelauncher_wait_handle` / `-upc_game_starter` / desktop-client / `UplayWebCore` processes.
2. Back up `settings.yaml` and set `user.offline: true` (CRLF-safe binary replace + reverse byte check), skipping the achievement cloud-sync stage.
3. Start `upc.exe -upc_desktop_mode --no-sandbox --in-process-gpu --disable-gpu --remote-debugging-port=9222`.
4. Click `button[data-e2e=button-play]` inside the `[role=gridcell]` whose `[data-e2e=game-name]` is `Anno 1800`, via a zero-dependency WebSocket/CDP client (`src/uc_cdp.py`).
5. Poll `launcher_log.txt` from a pre-click byte offset for `ApiProcessConnection.cpp (124)`.

`user.offline` is written back to `false` by the client within a minute, so the patch re-applies it on every run — that is intentional, closed-loop behaviour.

### Known limitations

- Offline mode: cloud saves, friends and online features are unavailable; `WSConnection.cpp (537) 403` lines in the log are expected noise.
- **Do not** use the Steam library "Play" button — it re-enters the `-gamelauncher_wait_handle` chain.
- Depends on CEF `data-e2e` DOM attributes; a major Ubisoft Connect UI redesign may need `CLICK_JS` updated.
- DevTools port binds to `127.0.0.1` only; the patch opens no inbound port.
- Step 1 sends `kill -9` to processes matching the four patterns above; close other Ubisoft Connect windows first.
- Tested only on CrossOver 26.3 + Ubisoft Connect 175.4.13459; other versions unverified. This is a **workaround**, not a Wine fix.

### Troubleshooting

| Symptom | What to check |
|---|---|
| `端口未就绪` / CDP port not ready | `~/Library/Logs/anno1800-uc-fix-client.log`; confirm `libcef.dll` supports DevTools and port 9222 is free (`UC_CDP_PORT` to change) |
| `界面按钮未就绪` after 6 attempts | `python3 src/uc_cdp.py pages`, ensure the library tile loaded and the account is signed in; pass `UC_GAME_NAME` if your tile is localized |
| `90 秒内未出现握手` | `launcher_log.txt`: look for `PlayGame.cpp (1618) Launch Game` and `ApiProcessConnection.cpp (124)`; re-run with `--verbose` |
| `MISS` in `--check` | Set `UC_BOTTLE` / `CX_BOTTLE` / `UC_WINE` |
| Steam install script reverts things | Steam may restore `Support/Ubisoft/UbisoftConnectInstaller.exe` and rewrite `settings.yaml`; simply re-run the patch entry |

Manual fallback without CDP: launch the desktop client yourself, then click "开始游戏" in the library. Verification commands:

```bash
python3 src/uc_cdp.py pages
python3 src/uc_cdp.py eval "Ubisoft Connect" "document.title"
grep -aE "ApiProcessConnection.cpp \(124\)|product id 4554|API version" \
  "$HOME/Library/Application Support/CrossOver/Bottles/Steam/drive_c/Program Files (x86)/Ubisoft/Ubisoft Game Launcher/logs/launcher_log.txt" | tail
```

### Repository layout & source

```
anno1800-crossover-uc-fix/
├── README.md                       # this file (EN / 简体中文)
├── LICENSE                         # MIT
├── install.command                 # self-test + optional Desktop entry
├── uninstall.command               # revert offline flag + Desktop entry
├── 启动Anno1800.command            # double-click launcher (main entry)
├── src/
│   ├── anno1800_uc_fix.py          # five-step patch, stdlib only
│   └── uc_cdp.py                   # minimal WebSocket/CDP client, stdlib only
├── docs/
│   ├── 排查复盘.md                  # full evidence chain, ruled-out causes
│   └── 操作指引.md                  # step-by-step guide, verification, rollback, FAQ
└── assets/achievements-sync-hang.png
```

No binaries, no network calls, no telemetry. `settings.yaml` backups are written next to the original as `.bak_ucfix_YYYYMMDD_HHMM`.

### Credits & license

MIT — see [LICENSE](LICENSE). Independent community workaround; not affiliated with Ubisoft, CodeWeavers, Valve or Apple. Diagnostics were derived from Ubisoft Connect's own `launcher_log.txt` / `service_log.txt`, Steam's `gameprocess_log.txt`, `lsof` on wineserver pipe FDs, and strings inside `UbisoftGameLauncher.exe`.

---

## 简体中文

### 环境要求

- Apple Silicon Mac + macOS + CrossOver 26.x，装有 Ubisoft Connect 的 bottle（默认 `Steam`）
- Steam 版《纪元 1800》已安装、Ubisoft Connect 账号**已登录**（`Login Type: ticket, platform: Steam`）
- Python 3（系统自带即可），**零第三方依赖**
- 客户端自带的 `libcef.dll` 支持 DevTools（13459 版本实测为 CEF Chrome/135.0.7049.85）

### 安装

1. `git clone https://github.com/huanhui109/anno1800-crossover-uc-fix.git`（或 `Code → Download ZIP`）
2. 双击 **`install.command`**：环境自检，可选在桌面创建启动入口软链接
3. **双击 `启动Anno1800.command`**（或桌面入口）代替 Steam 库的「开始游戏」

命令行等价用法与可选配置见英文部分；环境变量 `UC_BOTTLE` / `CX_BOTTLE` / `UC_WINE` / `UC_CDP_PORT` / `UC_GAME_NAME`，`settings.yaml` 会自动在 `drive_c/users/*/AppData/Local/Ubisoft Game Launcher/` 下探测。

### 卸载

双击 **`uninstall.command`**：移除桌面软链接、把 `user.offline` 恢复为 `false`（带时间戳备份）。不会结束正在运行的游戏，也不会卸载 Ubisoft Connect。想回到原来会卡住的启动链，直接用 Steam 库启动即可。

### 修了什么（技术摘要）

Steam 三段式启动链：占位 `Anno1800.exe -uplay_steam_mode` → `UbisoftGameLauncher.exe -gamelauncher_wait_handle … -upc_exe_path …` → 真正的 `Anno1800.exe … /devicetype DX12`。32 位启动器内置 `game_starter.proto`（`StartReq` / `StartGrantedRsp` / `PipeProtoBufHandler` / `\\.\pipe\` / `SteamProofOfPurchase`），须经命名管道发送首帧 `StartReq`。Wine 的 overlapped I/O 下，客户端 `UplayServicePipeHandler.cpp (223) Accepted connection` 与服务侧 `PolledPipeSocket.cpp (311/360) … code: 109`（`ERROR_BROKEN_PIPE`）**同秒成对出现**，每约 5 秒重连成死循环；`upc.exe` 收不到首帧，`PlayGame.cpp (1606) Gamestarter must be initialized` 无超时死等 —— 成就同步转圈只是等待界面。

桌面模式 `-upc_desktop_mode` 走内部启动路径，完全不需要 `GameStartPipe` / 等待句柄。反证：桌面模式在 09:54:49 **也**打了一次 `PlayGame.cpp (1606)`，但 09:54:54 握手成功，说明这句日志本身不致命，只有坏链模式才让它变成无限等待。

补丁五步：① 清卡死会话 → ② 备份并置 `user.offline: true`（CRLF 安全的二进制精确替换 + 反向字节校验）→ ③ 桌面模式 + `--remote-debugging-port=9222` 启动 → ④ 用零依赖 WebSocket/CDP 客户端点击 `button[data-e2e=button-play]` → ⑤ 从点击前字节偏移轮询 `ApiProcessConnection.cpp (124)`。

`user.offline` 会被客户端在一分钟内写回 `false`，所以补丁每次运行都重新置位，这是有意的闭环设计。

### 已知限制

- 离线模式下云存档、好友与在线功能不可用；日志里 `WSConnection.cpp (537) 403` 是预期噪音
- **不要**用 Steam 库「开始游戏」，它会重新进入 `-gamelauncher_wait_handle` 坏链
- 依赖 CEF 的 `data-e2e` DOM 属性；客户端 UI 大改版可能需要更新 `CLICK_JS`
- 调试端口只绑定 `127.0.0.1`，不开放入站端口
- 第 1 步会对匹配四种模式的进程发 `kill -9`，运行前请先关掉其他 Ubisoft Connect 窗口
- 仅在 CrossOver 26.3 + Ubisoft Connect 175.4.13459 组合实测；这是**绕过方案**，不是 Wine 本身的修复

### 排错

| 现象 | 检查 |
|---|---|
| `端口未就绪` | `~/Library/Logs/anno1800-uc-fix-client.log`；确认 `libcef.dll` 支持 DevTools、9222 未被占用（可用 `UC_CDP_PORT` 改） |
| 6 次后仍 `界面按钮未就绪` | `python3 src/uc_cdp.py pages`，确认游戏库卡片已加载、账号已登录；本地化卡片名用 `UC_GAME_NAME` 指定 |
| `90 秒内未出现握手` | 看 `launcher_log.txt` 有无 `PlayGame.cpp (1618) Launch Game` 与 `ApiProcessConnection.cpp (124)`；用 `--verbose` 重跑 |
| `--check` 出现 `MISS` | 用 `UC_BOTTLE` / `CX_BOTTLE` / `UC_WINE` 指定路径 |
| Steam 安装脚本又改回配置 | Steam 可能恢复 `UbisoftConnectInstaller.exe` 并重写 `settings.yaml`；重跑补丁入口即可 |

不用 CDP 的手动兜底：自己启动桌面模式客户端，在游戏库点「开始游戏」。验证命令见英文部分。

### 目录结构与源码

```
anno1800-crossover-uc-fix/
├── README.md                       # 本文件（EN / 简体中文）
├── LICENSE                         # MIT
├── install.command                 # 自检 + 可选桌面入口
├── uninstall.command               # 撤销 offline 与桌面入口
├── 启动Anno1800.command            # 双击启动（主入口）
├── src/
│   ├── anno1800_uc_fix.py          # 五步补丁，仅标准库
│   └── uc_cdp.py                   # 极简 WebSocket/CDP 客户端，仅标准库
├── docs/
│   ├── 排查复盘.md                  # 完整证据链与排除清单
│   └── 操作指引.md                  # 分步操作、验证、回滚、FAQ
└── assets/achievements-sync-hang.png
```

无二进制文件、无网络请求、无上报。`settings.yaml` 备份写在原文件同目录，命名为 `.bak_ucfix_YYYYMMDD_HHMM`。

### 致谢与许可

MIT，见 [LICENSE](LICENSE)。独立社区绕过方案，与 Ubisoft、CodeWeavers、Valve、Apple 均无关。诊断依据来自 Ubisoft Connect 自身的 `launcher_log.txt` / `service_log.txt`、Steam 的 `gameprocess_log.txt`、wineserver 管道 fd 的 `lsof` 结果，以及 `UbisoftGameLauncher.exe` 内的字符串。
