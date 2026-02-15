#!/bin/bash
# 加载Agent网络拓扑到OpenSN

OPENSN_HOST=${OPENSN_HOST:-"127.0.0.1"}
OPENSN_PORT=${OPENSN_PORT:-"8888"}
BASE_URL="http://${OPENSN_HOST}:${OPENSN_PORT}"
TOPOLOGY_DIR="$(dirname "$0")/topology"

echo "========================================"
echo "Agent Network Topology Loader"
echo "OpenSN: $BASE_URL"
echo "========================================"

# 检查OpenSN是否运行
echo "检查OpenSN连接..."
if ! curl -s --connect-timeout 5 "${BASE_URL}/api/platform/status" > /dev/null 2>&1; then
    echo "错误: 无法连接到 OpenSN (${BASE_URL})"
    echo "请确保 NodeDaemon 正在运行"
    exit 1
fi
echo "OpenSN 连接成功"

# 1. 更新实例类型配置 (emu_config)
echo ""
echo "步骤1: 更新实例类型配置..."
EMU_CONFIG=$(cat "${TOPOLOGY_DIR}/agent_emu_config.json")

# 直接发送配置，不需要包装在instance_type_config中
RESPONSE=$(curl -s -X POST "${BASE_URL}/api/emulation/update" \
    -H "Content-Type: application/json" \
    -d "${EMU_CONFIG}")

if echo "$RESPONSE" | grep -q '"status":0'; then
    echo "✓ 实例类型配置更新成功"
else
    echo "⚠ 更新响应: $RESPONSE"
fi

# 2. 加载拓扑配置
echo ""
echo "步骤2: 加载拓扑..."
TOPOLOGY=$(cat "${TOPOLOGY_DIR}/agent_topology_config.json")

RESPONSE=$(curl -s -X POST "${BASE_URL}/api/emulation/topology" \
    -H "Content-Type: application/json" \
    -d "${TOPOLOGY}")

if echo "$RESPONSE" | grep -q '"status":0'; then
    echo "✓ 拓扑加载成功"
else
    echo "⚠ 加载响应: $RESPONSE"
fi

# 3. 检查实例状态
echo ""
echo "步骤3: 检查实例..."
sleep 2
INSTANCES=$(curl -s "${BASE_URL}/api/instance/")
INSTANCE_COUNT=$(echo "$INSTANCES" | python3 -c "import sys, json; d=json.load(sys.stdin); print(len(d.get('data',{})))" 2>/dev/null || echo "0")
echo "当前实例数: ${INSTANCE_COUNT}"

echo ""
echo "========================================"
echo "拓扑加载完成"
echo "访问 OpenSN UI: ${BASE_URL}"
echo "监控面板: http://localhost:5006 (需启动仿真)"
echo "========================================"
