#!/usr/bin/env python3
"""
Light Agent - 状态采集服务
采集节点的CPU、内存、网络等监控信息
"""

import os
import json
import time
import psutil
from datetime import datetime
from flask import Flask, jsonify
from loguru import logger

app = Flask(__name__)

# 配置
AGENT_ID = os.environ.get("AGENT_ID", "light-unknown")
COLLECT_INTERVAL = int(os.environ.get("COLLECT_INTERVAL", "5"))

# 存储最近的监控数据
metrics_history = []
MAX_HISTORY = 60  # 保留最近60条记录

def collect_metrics():
    """采集系统监控指标"""
    try:
        # CPU使用率
        cpu_usage = psutil.cpu_percent(interval=1)
        
        # 内存使用
        memory = psutil.virtual_memory()
        memory_usage = memory.percent
        
        # 交换内存
        swap = psutil.swap_memory()
        swap_usage = swap.percent
        
        # 网络IO
        net_io = psutil.net_io_counters()
        
        # 磁盘使用
        disk = psutil.disk_usage('/')
        disk_usage = disk.percent
        
        # 系统负载 (Linux)
        try:
            load_avg = os.getloadavg()
            load_1m = load_avg[0]
        except:
            load_1m = 0.0
        
        metrics = {
            "agent_id": AGENT_ID,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "cpu_usage": round(cpu_usage, 2),
            "memory_usage": round(memory_usage, 2),
            "memory_total_mb": round(memory.total / (1024 * 1024), 2),
            "memory_available_mb": round(memory.available / (1024 * 1024), 2),
            "swap_usage": round(swap_usage, 2),
            "disk_usage": round(disk_usage, 2),
            "network_rx_bytes": net_io.bytes_recv,
            "network_tx_bytes": net_io.bytes_sent,
            "network_rx_packets": net_io.packets_recv,
            "network_tx_packets": net_io.packets_sent,
            "network_errors": net_io.errin + net_io.errout,
            "network_drops": net_io.dropin + net_io.dropout,
            "load_1m": round(load_1m, 2),
            "process_count": len(psutil.pids())
        }
        
        return metrics
        
    except Exception as e:
        logger.error(f"采集指标失败: {e}")
        return None

def background_collector():
    """后台定时采集"""
    global metrics_history
    while True:
        metrics = collect_metrics()
        if metrics:
            metrics_history.append(metrics)
            # 保持历史记录在限制内
            if len(metrics_history) > MAX_HISTORY:
                metrics_history = metrics_history[-MAX_HISTORY:]
            logger.debug(f"采集到指标: CPU={metrics['cpu_usage']}%, MEM={metrics['memory_usage']}%")
        time.sleep(COLLECT_INTERVAL)

@app.route('/health', methods=['GET'])
def health():
    """健康检查"""
    return jsonify({
        "status": "healthy",
        "agent_id": AGENT_ID,
        "type": "light-agent"
    })

@app.route('/metrics', methods=['GET'])
def get_metrics():
    """获取最新监控指标"""
    if metrics_history:
        return jsonify(metrics_history[-1])
    else:
        return jsonify({"error": "No metrics available yet"}), 503

@app.route('/metrics/history', methods=['GET'])
def get_metrics_history():
    """获取历史监控指标"""
    return jsonify({
        "agent_id": AGENT_ID,
        "count": len(metrics_history),
        "history": metrics_history[-10:]  # 返回最近10条
    })

@app.route('/status', methods=['GET'])
def get_status():
    """获取完整状态报告"""
    metrics = collect_metrics()
    if metrics:
        return jsonify({
            "type": "status_report",
            "agent_id": AGENT_ID,
            "agent_type": "light",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "metrics": metrics
        })
    else:
        return jsonify({"error": "Failed to collect metrics"}), 500

if __name__ == '__main__':
    import threading
    
    logger.info(f"Light Agent [{AGENT_ID}] - 状态采集服务启动")
    
    # 启动后台采集线程
    collector_thread = threading.Thread(target=background_collector, daemon=True)
    collector_thread.start()
    
    # 启动Flask服务
    app.run(host='0.0.0.0', port=5001, threaded=True)
