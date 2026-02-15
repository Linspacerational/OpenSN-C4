#!/usr/bin/env python3
"""
Detect Agent - 状态聚合服务
接收并聚合管辖范围内所有Light Agent的状态报告
"""

import os
import json
import time
from datetime import datetime, timedelta
from flask import Flask, request, jsonify
from loguru import logger
import threading

app = Flask(__name__)

# 配置
AGENT_ID = os.environ.get("AGENT_ID", "detect-unknown")
STATUS_TIMEOUT = int(os.environ.get("STATUS_TIMEOUT", "60"))  # 超时时间（秒）

# 存储各Light Agent的状态
agent_status_store = {}  # {agent_id: {status_data, last_update}}
agent_status_lock = threading.Lock()

# 聚合统计
aggregated_stats = {
    "total_reports": 0,
    "active_agents": 0,
    "last_update": None
}

def is_agent_active(agent_data):
    """检查Agent是否活跃"""
    last_update = agent_data.get("last_update")
    if not last_update:
        return False
    
    elapsed = (datetime.utcnow() - last_update).total_seconds()
    return elapsed < STATUS_TIMEOUT

def cleanup_inactive_agents():
    """清理不活跃的Agent记录"""
    global agent_status_store, aggregated_stats
    
    with agent_status_lock:
        inactive = []
        for agent_id, data in agent_status_store.items():
            if not is_agent_active(data):
                inactive.append(agent_id)
        
        for agent_id in inactive:
            logger.warning(f"Agent {agent_id} 已失联，移出活跃列表")
            # 不删除，只标记为失联
            agent_status_store[agent_id]["active"] = False
        
        # 更新统计
        aggregated_stats["active_agents"] = sum(
            1 for d in agent_status_store.values() if d.get("active", False)
        )

def background_cleanup():
    """后台清理任务"""
    while True:
        time.sleep(30)
        cleanup_inactive_agents()

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        "status": "healthy",
        "agent_id": AGENT_ID,
        "type": "detect-agent",
        "service": "status_aggregator"
    })

@app.route('/report', methods=['POST'])
def receive_report():
    """接收Light Agent的状态报告"""
    global agent_status_store, aggregated_stats
    
    try:
        data = request.json
        agent_id = data.get("agent_id", "unknown")
        
        with agent_status_lock:
            agent_status_store[agent_id] = {
                "status": data,
                "last_update": datetime.utcnow(),
                "active": True
            }
            aggregated_stats["total_reports"] += 1
            aggregated_stats["last_update"] = datetime.utcnow().isoformat()
            aggregated_stats["active_agents"] = sum(
                1 for d in agent_status_store.values() if d.get("active", False)
            )
        
        logger.debug(f"收到 {agent_id} 的状态报告")
        
        return jsonify({
            "status": "received",
            "agent_id": agent_id,
            "timestamp": datetime.utcnow().isoformat()
        })
        
    except Exception as e:
        logger.error(f"处理状态报告失败: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/agents', methods=['GET'])
def list_agents():
    """列出所有已知的Light Agent"""
    with agent_status_lock:
        agents = []
        for agent_id, data in agent_status_store.items():
            status = data.get("status", {})
            metrics = status.get("metrics", status)
            agents.append({
                "agent_id": agent_id,
                "active": data.get("active", False),
                "last_update": data.get("last_update").isoformat() if data.get("last_update") else None,
                "cpu_usage": metrics.get("cpu_usage", 0),
                "memory_usage": metrics.get("memory_usage", 0)
            })
        
        return jsonify({
            "detector_id": AGENT_ID,
            "agent_count": len(agents),
            "active_count": sum(1 for a in agents if a["active"]),
            "agents": agents
        })

@app.route('/agents/<agent_id>', methods=['GET'])
def get_agent_status(agent_id):
    """获取特定Agent的详细状态"""
    with agent_status_lock:
        if agent_id not in agent_status_store:
            return jsonify({"error": f"Agent {agent_id} not found"}), 404
        
        data = agent_status_store[agent_id]
        return jsonify({
            "agent_id": agent_id,
            "active": data.get("active", False),
            "last_update": data.get("last_update").isoformat() if data.get("last_update") else None,
            "status": data.get("status", {})
        })

@app.route('/stats', methods=['GET'])
def get_stats():
    """获取聚合统计信息"""
    return jsonify({
        "detector_id": AGENT_ID,
        "stats": aggregated_stats,
        "agent_count": len(agent_status_store)
    })

@app.route('/metrics/all', methods=['GET'])
def get_all_metrics():
    """获取所有Agent的指标（供故障检测使用）"""
    with agent_status_lock:
        all_metrics = []
        for agent_id, data in agent_status_store.items():
            if data.get("active", False):
                status = data.get("status", {})
                metrics = status.get("metrics", status)
                metrics["agent_id"] = agent_id
                all_metrics.append(metrics)
        
        return jsonify({
            "detector_id": AGENT_ID,
            "timestamp": datetime.utcnow().isoformat(),
            "metrics": all_metrics
        })

if __name__ == '__main__':
    logger.info(f"Detect Agent [{AGENT_ID}] - 状态聚合服务启动")
    
    # 启动后台清理线程
    cleanup_thread = threading.Thread(target=background_cleanup, daemon=True)
    cleanup_thread.start()
    
    app.run(host='0.0.0.0', port=5003, threaded=True)
