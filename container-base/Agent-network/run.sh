#!/bin/bash
# Agent Network 启动脚本
# 启动 NodeDaemon 并加载 Agent 拓扑

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DAEMON_DIR="$SCRIPT_DIR/../../daemon/opensn-daemon"
CONFIGURATOR_DIR="$SCRIPT_DIR/../../TopoConfigurators/AgentNetwork"
CONFIGURATOR_LOG="$CONFIGURATOR_DIR/configurator.log"
CONFIGURATOR_PID="$CONFIGURATOR_DIR/configurator.pid"

# 确保终端状态正常
stty sane 2>/dev/null || true

printf "==========================================\n"
printf "  Agent Network 启动脚本\n"
printf "==========================================\n"
printf "\n"

# 1. 先清理旧环境
printf "[1/4] 清理旧环境...\n"
"$SCRIPT_DIR/stop.sh" 2>/dev/null || true
sleep 1

# 重置终端
stty sane 2>/dev/null || true

# 2. 启动 NodeDaemon (会自动清空 etcd 数据)
printf "\n"
printf "[2/4] 启动 NodeDaemon...\n"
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
printf "[3/4] 加载 Agent 拓扑...\n"
sleep 2

cd "$SCRIPT_DIR"
./load_topology.sh

# 重置终端
stty sane 2>/dev/null || true

# 4. 启动 Agent Configurator (位置更新服务)
printf "\n"
printf "[4/4] 启动 Agent Configurator...\n"
cd "$CONFIGURATOR_DIR"

# 清空旧日志
> "$CONFIGURATOR_LOG"

# 后台运行 python main.py (使用 conda 环境)
setsid bash -c "source /home/lins/code/python/miniconda3/etc/profile.d/conda.sh && conda activate opensn-standard && python3 main.py >> '$CONFIGURATOR_LOG' 2>&1" &
CONF_PID=$!
echo "$CONF_PID" > "$CONFIGURATOR_PID"
disown 2>/dev/null || true

sleep 2

# 检查 python main.py 进程 (由 bash -c 启动的子进程)
ACTUAL_PID=$(pgrep -f "python3 main.py" | head -1)
if [ -n "$ACTUAL_PID" ]; then
    echo "$ACTUAL_PID" > "$CONFIGURATOR_PID"
    printf "  - Agent Configurator 已启动 (PID: %s)\n" "$ACTUAL_PID"
    printf "  - 日志: %s\n" "$CONFIGURATOR_LOG"
else
    printf "  - 警告: Agent Configurator 启动失败，请检查日志\n"
fi

# 确保终端状态正常
stty sane 2>/dev/null || true

printf "\n"
printf "==========================================\n"
printf "  Agent Network 启动完成!\n"
printf "==========================================\n"
printf "\n"
printf "WebUI: http://localhost:8888\n"
printf "Daemon日志: tail -f %s/daemon.log\n" "$DAEMON_DIR"
printf "Configurator日志: tail -f %s\n" "$CONFIGURATOR_LOG"
printf "停止服务: ./stop.sh\n"
printf "\n" 

