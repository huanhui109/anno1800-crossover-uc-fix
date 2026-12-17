#!/bin/bash
# 双击运行：Anno 1800 / Ubisoft Connect 启动链补丁（CrossOver / macOS）
cd "$(dirname "$0")" || exit 1
echo "=== Anno 1800 启动补丁 ==="
env -u PYTHONPATH python3 src/anno1800_uc_fix.py --verbose "$@"
code=$?
echo
echo "退出码: $code  （窗口可关闭）"
exit $code
