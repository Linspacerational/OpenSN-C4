#!/bin/bash
echo "=========================================="
echo "  Detect Agent (AI检测节点) Starting..."
echo "  Agent ID: ${AGENT_ID:-unknown}"
echo "  Ground Agent: ${GROUND_AGENT_HOST:-not-configured}"
echo "=========================================="

# 启动状态聚合服务（接收Light Agent报告）
python /app/status_aggregator.py &

# 启动故障检测服务（AI模型）
python /app/fault_detector.py &

# 启动与Ground Agent的通信服务
python /app/ground_communicator.py &

# 启动指令分发服务
python /app/command_dispatcher.py &

# 保持容器运行
tail -f /dev/null
