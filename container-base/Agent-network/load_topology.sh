#!/bin/bash
# 加载Agent网络拓扑到OpenSN

OPENSN_HOST=${OPENSN_HOST:-"127.0.0.1"}
OPENSN_PORT=${OPENSN_PORT:-"8888"}
BASE_URL="http://${OPENSN_HOST}:${OPENSN_PORT}"
TOPOLOGY_DIR="$(dirname "$0")/topology"

# 重置终端
stty sane 2>/dev/null || true

printf "========================================\n"
printf "Agent Network Topology Loader\n"
printf "OpenSN: %s\n" "$BASE_URL"
printf "========================================\n"

# 检查OpenSN是否运行
printf "检查OpenSN连接...\n"
if ! curl -s --noproxy '*' --connect-timeout 5 "${BASE_URL}/api/node/" > /dev/null 2>&1; then
    printf "错误: 无法连接到 OpenSN (%s)\n" "$BASE_URL"
    printf "请确保 NodeDaemon 正在运行\n"
    exit 1
fi
printf "OpenSN 连接成功\n"

# 0. 清除原有配置
printf "\n"
printf "步骤0: 清除原有配置...\n"
RESPONSE=$(curl -s --noproxy '*' -X POST "${BASE_URL}/api/emulation/reset" \
    -H "Content-Type: application/json")

if echo "$RESPONSE" | grep -q '"code":0'; then
    printf "✓ 原有配置已清除\n"
else
    printf "⚠ 清除响应: %s\n" "$RESPONSE"
fi
sleep 1

# 1. 更新实例类型配置 (emu_config)
printf "\n"
printf "步骤1: 更新实例类型配置...\n"
EMU_CONFIG=$(cat "${TOPOLOGY_DIR}/agent_emu_config.json")

RESPONSE=$(curl -s --noproxy '*' -X POST "${BASE_URL}/api/emulation/update" \
    -H "Content-Type: application/json" \
    -d "${EMU_CONFIG}")

if echo "$RESPONSE" | grep -q '"status":0'; then
    printf "✓ 实例类型配置更新成功\n"
else
    printf "⚠ 更新响应: %s\n" "$RESPONSE"
fi

# 2. 加载拓扑配置
printf "\n"
printf "步骤2: 加载拓扑...\n"
TOPOLOGY=$(cat "${TOPOLOGY_DIR}/agent_topology_config.json")

RESPONSE=$(curl -s --noproxy '*' -X POST "${BASE_URL}/api/emulation/topology" \
    -H "Content-Type: application/json" \
    -d "${TOPOLOGY}")

if echo "$RESPONSE" | grep -q '"status":0'; then
    printf "✓ 拓扑加载成功\n"
else
    printf "⚠ 加载响应: %s\n" "$RESPONSE"
fi

# 3. 检查实例状态
printf "\n"
printf "步骤3: 检查实例...\n"
sleep 2
INSTANCES=$(curl -s --noproxy '*' "${BASE_URL}/api/instance/")
INSTANCE_COUNT=$(echo "$INSTANCES" | python3 -c "import sys, json; d=json.load(sys.stdin); print(len(d.get('data',{})))" 2>/dev/null || echo "0")
printf "当前实例数: %s\n" "$INSTANCE_COUNT"

printf "\n"
printf "========================================\n"
printf "拓扑加载完成\n"
printf "访问 OpenSN UI: %s\n" "$BASE_URL"
printf "监控面板: http://localhost:5006 (需启动仿真)\n"
printf "========================================\n"
