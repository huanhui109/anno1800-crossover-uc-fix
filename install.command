#!/bin/bash
# install.command — 环境自检 + 可选桌面启动入口
# 不改动游戏文件、不改动 Wine、不改动 Ubisoft Connect 安装目录。
cd "$(dirname "$0")" || exit 1
echo "=== Anno 1800 / Ubisoft Connect 启动链补丁 · 安装 ==="
echo
env -u PYTHONPATH python3 src/anno1800_uc_fix.py --check || exit 1
echo
LINK="$HOME/Desktop/启动Anno1800.command"
if [ "$1" = "--desktop" ]; then
    ans=y
else
    read -r -p "在桌面创建启动入口？(会在桌面放一个指向本仓库的软链接) [y/N] " ans
fi
case "$ans" in
    y|Y|yes|YES)
        ln -sfn "$PWD/启动Anno1800.command" "$LINK"
        echo "已创建：$LINK"
        ;;
    *)
        echo "跳过。以后可直接双击仓库里的 启动Anno1800.command"
        ;;
esac
echo
echo "安装完成。以后从桌面入口启动，不要用 Steam 库的「开始游戏」按钮。"
echo "详见 docs/操作指引.md"
