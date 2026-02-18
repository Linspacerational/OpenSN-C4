#!/bin/bash
# Agent Network 启动脚本
# 启动 NodeDaemon 并加载 Agent 拓扑

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DAEMON_DIR="$SCRIPT_DIR/../../daemon/opensn-daemon"

# 确保终端状态正常
stty sane 2>/dev/null || true

printf "==========================================\n"
printf "  Agent Network 启动脚本\n"
printf "==========================================\n"
printf "\n"

# 1. 先清理旧环境
printf "[1/3] 清理旧环境...\n"
"$SCRIPT_DIR/stop.sh" 2>/dev/null || true
sleep 1

# 重置终端
stty sane 2>/dev/null || true

# 2. 启动 NodeDaemon (会自动清空 etcd 数据)
printf "\n"
printf "[2/3] 启动 NodeDaemon...\n"
cd "$DAEMON_DIR"
./start_daemon.sh
if [ $? -ne 0 ]; then
    printf "错误: NodeDaemon 启动失败\n"
    stty sane 2>/dev/null || true
    exit 1
fi

# 重置终端
stty sane 2>/dev/null || true

# 3. 等待 daemon 完全启动并加载拓扑
printf "\n"
printf "[3/3] 加载 Agent 拓扑...\n"
sleep 2

cd "$SCRIPT_DIR"
./load_topology.sh

# 确保终端状态正常
stty sane 2>/dev/null || true

printf "\n"
printf "==========================================\n"
printf "  Agent Network 启动完成!\n"
printf "==========================================\n"
printf "\n"
printf "WebUI: http://localhost:8888\n"
printf "查看日志: tail -f %s/daemon.log\n" "$DAEMON_DIR"
printf "停止服务: ./stop.sh\n"
printf "\n" 

