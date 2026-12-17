#!/usr/bin/env python3
"""Anno 1800 / Ubisoft Connect on CrossOver - game-starter bypass patch.

Root cause
----------
CrossOver 26.3 (Wine) cannot carry the overlapped named-pipe I/O used by the
32-bit UbisoftGameLauncher.exe game-starter (game_starter.proto / StartReq).
UplayService reports `PolledPipeSocket.cpp (311/360) ... code: 109` on every
connection, so upc.exe never receives StartReq and PlayGame.cpp (1606) waits
forever behind the "正在将成就同步到云端" / "无法同步成就" splash.

Fix (no Wine patching, no game/loader file changes)
--------------------------------------------------
1. Kill the stuck `-gamelauncher_wait_handle` / `-upc_game_starter` session.
2. Force `user.offline: true` so the achievement cloud-sync stage is skipped.
3. Launch upc.exe in `-upc_desktop_mode` with `--remote-debugging-port=9222`.
4. Click the real "开始游戏" button through CEF DevTools Protocol.
   The desktop-mode client takes its internal launch path, which never needs
   the broken game-starter pipe.
5. Poll the launcher log for the Uplay API handshake.

Usage:
    python3 src/anno1800_uc_fix.py --check      # environment self-test only
    python3 src/anno1800_uc_fix.py --dry-run    # show steps, change nothing
    python3 src/anno1800_uc_fix.py --verbose    # apply the patch

Configuration (all optional, environment variables):
    UC_BOTTLE     full path to the CrossOver bottle (default: ~/Library/
                  Application Support/CrossOver/Bottles/$CX_BOTTLE)
    CX_BOTTLE     bottle name, default "Steam" (also passed to wine)
    UC_WINE       path to CrossOver's wine binary
    UC_CDP_PORT   CEF DevTools port, default 9222
    UC_GAME_NAME  game tile name in the library, default "Anno 1800"
"""
import glob
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import uc_cdp  # noqa: E402

HOME = os.path.expanduser("~")
BOTTLE = os.environ.get("UC_BOTTLE") or os.path.join(
    HOME, "Library", "Application Support", "CrossOver", "Bottles",
    os.environ.get("CX_BOTTLE", "Steam"),
)
UC = os.path.join(BOTTLE, "drive_c", "Program Files (x86)", "Ubisoft",
                  "Ubisoft Game Launcher")
WINE = os.environ.get("UC_WINE") or (
    "/Applications/CrossOver.app/Contents/SharedSupport/CrossOver/bin/wine"
)
LOG = os.path.join(UC, "logs", "launcher_log.txt")
CLIENT_LOG = os.path.join(HOME, "Library", "Logs", "anno1800-uc-fix-client.log")
CDP_PORT = int(os.environ.get("UC_CDP_PORT", "9222"))
GAME_NAME = os.environ.get("UC_GAME_NAME", "Anno 1800")
HANDSHAKE = "ApiProcessConnection.cpp (124)"
DRY = "--dry-run" in sys.argv
CHECK = "--check" in sys.argv
VERBOSE = "--verbose" in sys.argv


def find_settings():
    """settings.yaml lives under a per-user Windows profile inside the bottle."""
    pat = os.path.join(BOTTLE, "drive_c", "users", "*", "AppData", "Local",
                       "Ubisoft Game Launcher", "settings.yaml")
    hits = sorted(glob.glob(pat))
    return hits[0] if hits else ""


def say(msg):
    prefix = "[自检] " if CHECK else ("[预演] " if DRY else "[补丁] ")
    print(prefix + msg, flush=True)


def sh(args):
    return subprocess.run(args, capture_output=True, text=True).stdout.strip()


def preflight():
    say("环境自检")
    rows = [
        ("wine", WINE), ("bottle", BOTTLE), ("Ubisoft Connect", UC),
        ("launcher_log", LOG), ("settings.yaml", find_settings() or "(未找到)"),
        ("CDP 端口", str(CDP_PORT)), ("游戏库卡片名", GAME_NAME),
    ]
    for label, path in rows:
        ok = "OK " if (label == "CDP 端口" or label == "游戏库卡片名"
                       or (path.startswith("/") and os.path.exists(path))) else "MISS"
        say(f"  [{ok}] {label}: {path}")
    missing = [p for label, p in rows[:4] if not os.path.exists(p)]
    if missing:
        say("❌ 缺少必要路径，请用 UC_BOTTLE / UC_WINE 指定后重试")
        raise SystemExit(1)
    return True


def step1_clear_stuck_session():
    # Also clear the desktop client itself, otherwise step 3 would skip the
    # restart while its CEF children have just been killed.
    pids = sh([
        "pgrep", "-f",
        "gamelauncher_wait_handle|upc_game_starter|upc_desktop_mode|UplayWebCore",
    ])
    pids = [p for p in pids.split() if p.isdigit()]
    if not pids:
        say("步骤 1：无卡死的 gamestarter 会话，跳过")
        return
    say(f"步骤 1：清理卡死的 game-starter 会话（{len(pids)} 个进程）")
    if not DRY:
        for p in pids:
            subprocess.run(["kill", "-9", p], capture_output=True)
        time.sleep(3)


def step2_offline():
    settings = find_settings()
    if not settings:
        say("步骤 2：settings.yaml 不存在，跳过（客户端首次启动会生成）")
        return
    data = open(settings, "rb").read()
    if b"  offline: true\r\n" in data or b"  offline: true\n" in data:
        say("步骤 2：user.offline 已是 true，跳过")
        return
    crlf = b"  offline: false\r\n" in data
    old = b"  offline: false\r\n" if crlf else b"  offline: false\n"
    new = b"  offline: true\r\n" if crlf else b"  offline: true\n"
    if data.count(old) != 1:
        say("步骤 2：offline 键形态异常，不改动（请手动检查 settings.yaml）")
        return
    say("步骤 2：备份 settings.yaml 并置 user.offline=true（跳过成就云端同步）")
    if not DRY:
        bak = settings + ".bak_ucfix_" + time.strftime("%Y%m%d_%H%M")
        subprocess.run(["cp", "-p", settings, bak], check=True)
        changed = data.replace(old, new, 1)
        assert changed.replace(new, old, 1) == data, "反向字节校验失败"
        with open(settings, "wb") as f:
            f.write(changed)
        say("        备份：" + bak)


def cdp_alive():
    try:
        return any(
            p.get("type") == "page" and p.get("title") == "Ubisoft Connect"
            for p in uc_cdp.http_json("/json/list")
        )
    except Exception:
        return False


def step3_desktop_client():
    if cdp_alive():
        say("步骤 3：桌面模式客户端与调试端口已就绪，跳过重启")
        return
    say("步骤 3：以 -upc_desktop_mode 启动客户端（绕开 game-starter 管道）")
    if not DRY:
        env = dict(os.environ, CX_BOTTLE=os.environ.get("CX_BOTTLE", "Steam"))
        out = open(CLIENT_LOG, "a")
        subprocess.Popen(
            [WINE, r"C:\Program Files (x86)\Ubisoft\Ubisoft Game Launcher\upc.exe",
             "-upc_desktop_mode", "--no-sandbox", "--in-process-gpu",
             "--disable-gpu", f"--remote-debugging-port={CDP_PORT}"],
            env=env, stdout=out, stderr=subprocess.STDOUT, start_new_session=True,
        )
        for _ in range(40):
            if cdp_alive():
                say(f"        CEF DevTools 端口 {CDP_PORT} 已就绪")
                return
            time.sleep(1)
        say("        ⚠ 端口未就绪，请查看 " + CLIENT_LOG)
        raise SystemExit(2)


CLICK_JS = """(()=>{
  const cards=[...document.querySelectorAll('[data-e2e=game-name]')]
    .filter(e=>e.textContent.trim()===%s);
  const btn=cards.map(c=>c.closest('[role=gridcell]')?.querySelector('[data-e2e=button-play]'))
    .find(Boolean);
  if(!btn) return 'NO_BUTTON';
  btn.click();
  return 'CLICKED';
})()"""


def step4_click():
    say("步骤 4：通过 CDP 点击界面「开始游戏」")
    if DRY:
        return
    js = CLICK_JS % json.dumps(GAME_NAME, ensure_ascii=False)
    for attempt in range(6):
        try:
            ws = uc_cdp.WS(uc_cdp.find_page("Ubisoft Connect")["webSocketDebuggerUrl"])
            try:
                result = ws.evaluate(js)
            finally:
                ws.close()
            if result == "CLICKED":
                say("        已点击 button-play")
                return
            if VERBOSE:
                say(f"        第 {attempt+1} 次未找到按钮：{result}")
        except Exception as e:
            if VERBOSE:
                say(f"        第 {attempt+1} 次 CDP 异常：{e}")
        time.sleep(3)
    say("        ⚠ 界面按钮未就绪；请确认游戏库已加载后重跑本补丁")
    raise SystemExit(3)


def step5_verify(baseline):
    say("步骤 5：等待 Uplay API 握手（最多 90 秒）")
    if DRY:
        return
    deadline = time.time() + 90
    while time.time() < deadline:
        try:
            with open(LOG, "rb") as f:
                f.seek(baseline)
                tail = f.read().decode("utf-8", errors="replace")
            if HANDSHAKE in tail:
                line = next(l.strip() for l in tail.splitlines() if HANDSHAKE in l)
                say("✅ 握手成功：" + line)
                say("   游戏已启动。补丁完成。")
                return
        except OSError:
            pass
        time.sleep(2)
    say("❌ 90 秒内未出现握手，请检查日志：" + LOG)
    raise SystemExit(4)


def main():
    say("Anno 1800 / Ubisoft Connect 启动链补丁")
    preflight()
    if CHECK:
        return
    step1_clear_stuck_session()
    step2_offline()
    step3_desktop_client()
    baseline = os.path.getsize(LOG) if os.path.exists(LOG) else 0
    step4_click()
    step5_verify(baseline)


if __name__ == "__main__":
    main()
