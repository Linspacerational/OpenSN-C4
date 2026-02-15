#!/bin/bash
echo "=========================================="
echo "  Ground Agent (地面决策站) Starting..."
echo "  Agent ID: ${AGENT_ID:-ground-station}"
echo "=========================================="

# 启动故障决策服务（AI模型）
python /app/decision_engine.py &

# 启动监控面板
python /app/monitor_panel.py &

# 保持容器运行
tail -f /dev/null
