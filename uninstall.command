#!/bin/bash
# uninstall.command — 撤销补丁的持久影响（桌面入口 + user.offline）
# 不会结束正在运行的游戏，也不会卸载 Ubisoft Connect。
cd "$(dirname "$0")" || exit 1
echo "=== Anno 1800 / Ubisoft Connect 启动链补丁 · 卸载 ==="
LINK="$HOME/Desktop/启动Anno1800.command"
if [ -L "$LINK" ]; then
    rm "$LINK"
    echo "已移除桌面入口：$LINK"
else
    echo "桌面入口不存在，跳过"
fi
env -u PYTHONPATH python3 - <<'PY'
import glob, os, shutil, time
home = os.path.expanduser("~")
bottle = os.environ.get("UC_BOTTLE") or os.path.join(
    home, "Library", "Application Support", "CrossOver", "Bottles",
    os.environ.get("CX_BOTTLE", "Steam"))
pat = os.path.join(bottle, "drive_c", "users", "*", "AppData", "Local",
                   "Ubisoft Game Launcher", "settings.yaml")
hits = sorted(glob.glob(pat))
if not hits:
    print("settings.yaml 未找到，跳过")
else:
    p = hits[0]
    data = open(p, "rb").read()
    crlf = b"  offline: true\r\n" in data
    old = b"  offline: true\r\n" if crlf else b"  offline: true\n"
    new = b"  offline: false\r\n" if crlf else b"  offline: false\n"
    if data.count(old) == 1:
        bak = p + ".bak_uninstall_" + time.strftime("%Y%m%d_%H%M")
        shutil.copy2(p, bak)
        changed = data.replace(old, new, 1)
        assert changed.replace(new, old, 1) == data
        with open(p, "wb") as f:
            f.write(changed)
        print("已恢复 user.offline: false；备份：" + bak)
    else:
        print("user.offline 已是 false 或键形态异常，未改动")
PY
echo
echo "卸载完成。带 --remote-debugging-port 的客户端若仍在运行，可手动退出；"
echo "之后 Steam 库按钮会回到原来的（会卡住的）启动链。"
