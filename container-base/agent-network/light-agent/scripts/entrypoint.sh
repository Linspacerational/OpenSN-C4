#!/bin/bash
echo "=========================================="
echo "  Light Agent Starting..."
echo "  Agent ID: ${AGENT_ID:-unknown}"
echo "  Detect Agent: ${DETECT_AGENT_HOST:-not-configured}"
echo "=========================================="

# 启动状态采集服务
python /app/status_collector.py &

# 启动指令执行服务
python /app/command_executor.py &

# 启动主循环（向Detect Agent汇报）
python /app/reporter.py &

# 保持容器运行
tail -f /dev/null
