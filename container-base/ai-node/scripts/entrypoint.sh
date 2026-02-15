#!/bin/bash
echo "Starting AI Node..."
echo "Node ID: $NODE_ID"

# 启动模型服务器
python /app/model_server.py &

# 保持容器运行
tail -f /dev/null
