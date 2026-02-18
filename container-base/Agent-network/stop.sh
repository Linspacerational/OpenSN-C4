#!/bin/bash
# Agent Network 停止脚本
# 停止所有 Agent 容器和 NodeDaemon

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ETCD_CONTAINER="opensn_etcd"

# 重置终端
stty sane 2>/dev/null || true

printf "==========================================\n"
printf "  Agent Network 停止脚本\n"
printf "==========================================\n"
printf "\n"

# 1. 停止所有 Agent 相关容器
printf "[1/3] 停止 Agent 容器...\n"
CONTAINERS=$(docker ps -aq --filter "name=ground-agent" --filter "name=light-agent" --filter "name=detect-agent" --filter "name=GroundAgent" --filter "name=LightAgent" --filter "name=DetectAgent" 2>/dev/null)
if [ -n "$CONTAINERS" ]; then
    docker stop $CONTAINERS 2>/dev/null || true
    docker rm -f $CONTAINERS 2>/dev/null || true
    printf "  - 已停止并删除 Agent 容器\n"
else
    printf "  - 没有运行中的 Agent 容器\n"
fi

# 2. 停止 NodeDaemon 和 gotty
printf "[2/3] 停止 NodeDaemon...\n"
sudo pkill -9 NodeDaemon 2>/dev/null && printf "  - 已停止 NodeDaemon\n" || printf "  - NodeDaemon 未运行\n"
sudo pkill -9 gotty 2>/dev/null && printf "  - 已停止 gotty\n" || printf "  - gotty 未运行\n"

# 3. 清理 etcd 数据 (使用 docker exec)
printf "[3/3] 清理 etcd 数据...\n"
docker exec $ETCD_CONTAINER etcdctl del --prefix "/node_" > /dev/null 2>&1
printf "  - 已删除 /node_* 键\n"
docker exec $ETCD_CONTAINER etcdctl del --prefix "/OpenSN/" > /dev/null 2>&1
printf "  - 已删除 /OpenSN/* 键\n"
docker exec $ETCD_CONTAINER etcdctl del "/next_node_index" > /dev/null 2>&1
docker exec $ETCD_CONTAINER etcdctl put "/next_node_index" "0" > /dev/null 2>&1
printf "  - 已重置 /next_node_index 为 0\n"

# 验证
VALUE=$(docker exec $ETCD_CONTAINER etcdctl get "/next_node_index" --print-value-only 2>/dev/null)
printf "  - 验证: next_node_index = %s\n" "$VALUE"

# 重置终端
stty sane 2>/dev/null || true

printf "\n"
printf "==========================================\n"
printf "  Agent Network 已停止\n"
printf "==========================================\n"
printf "\n"
