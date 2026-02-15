#!/usr/bin/env python3
"""
Detect Agent - 地面站通信服务
负责与Ground Agent通信，上报故障和接收指令
"""

import os
import json
import time
import requests
from datetime import datetime
from flask import Flask, request, jsonify
from loguru import logger
import threading

app = Flask(__name__)

# 配置
AGENT_ID = os.environ.get("AGENT_ID", "detect-unknown")
GROUND_AGENT_HOST = os.environ.get("GROUND_AGENT_HOST", "")
GROUND_AGENT_PORT = int(os.environ.get("GROUND_AGENT_PORT", "5005"))
REPORT_INTERVAL = int(os.environ.get("GROUND_REPORT_INTERVAL", "30"))
FAULT_DETECTOR_PORT = 5000

# 待分发的指令队列
pending_commands = {}  # {agent_id: [commands]}
command_lock = threading.Lock()

# 已上报的故障
reported_faults = []

def get_current_faults():
    """从故障检测服务获取当前故障"""
    try:
        response = requests.get(f"http://127.0.0.1:{FAULT_DETECTOR_PORT}/faults", timeout=5)
        if response.status_code == 200:
            return response.json().get("faults", [])
    except Exception as e:
        logger.error(f"获取故障信息失败: {e}")
    return []

def report_faults_to_ground():
    """向Ground Agent报告故障"""
    global reported_faults
    
    if not GROUND_AGENT_HOST:
        logger.debug("未配置Ground Agent，跳过故障上报")
        return
    
    faults = get_current_faults()
    
    # 只上报严重故障和警告
    significant_faults = [f for f in faults if f["severity"] in ["warning", "critical"]]
    
    if not significant_faults:
        return
    
    try:
        report_data = {
            "type": "fault_report",
            "detector_id": AGENT_ID,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "fault_count": len(significant_faults),
            "faults": significant_faults
        }
        
        url = f"http://{GROUND_AGENT_HOST}:{GROUND_AGENT_PORT}/report"
        response = requests.post(url, json=report_data, timeout=10)
        
        if response.status_code == 200:
            logger.info(f"故障报告已发送到Ground Agent ({len(significant_faults)} 个故障)")
            reported_faults = significant_faults
        else:
            logger.warning(f"故障上报失败: {response.status_code}")
            
    except requests.exceptions.ConnectionError:
        logger.warning(f"无法连接到Ground Agent: {GROUND_AGENT_HOST}:{GROUND_AGENT_PORT}")
    except Exception as e:
        logger.error(f"故障上报异常: {e}")

def fetch_commands_from_ground():
    """从Ground Agent获取指令"""
    global pending_commands
    
    if not GROUND_AGENT_HOST:
        return
    
    try:
        url = f"http://{GROUND_AGENT_HOST}:{GROUND_AGENT_PORT}/commands/{AGENT_ID}"
        response = requests.get(url, timeout=5)
        
        if response.status_code == 200:
            commands = response.json().get("commands", [])
            
            with command_lock:
                for cmd in commands:
                    target = cmd.get("target_agent", "")
                    if target:
                        if target not in pending_commands:
                            pending_commands[target] = []
                        pending_commands[target].append(cmd)
                        logger.info(f"收到指令: {cmd.get('action')} -> {target}")
                        
    except Exception as e:
        logger.debug(f"获取指令异常: {e}")

def ground_communication_loop():
    """与Ground Agent的通信循环"""
    while True:
        try:
            # 上报故障
            report_faults_to_ground()
            
            # 获取指令
            fetch_commands_from_ground()
            
        except Exception as e:
            logger.error(f"通信循环异常: {e}")
        
        time.sleep(REPORT_INTERVAL)

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        "status": "healthy",
        "agent_id": AGENT_ID,
        "service": "ground_communicator",
        "ground_agent": f"{GROUND_AGENT_HOST}:{GROUND_AGENT_PORT}" if GROUND_AGENT_HOST else "not-configured"
    })

@app.route('/commands/<agent_id>', methods=['GET'])
def get_commands_for_agent(agent_id):
    """获取发给特定Light Agent的指令"""
    with command_lock:
        commands = pending_commands.pop(agent_id, [])
        return jsonify({
            "detector_id": AGENT_ID,
            "target_agent": agent_id,
            "commands": commands
        })

@app.route('/commands/pending', methods=['GET'])
def get_all_pending_commands():
    """获取所有待分发的指令"""
    with command_lock:
        return jsonify({
            "detector_id": AGENT_ID,
            "pending": {k: len(v) for k, v in pending_commands.items()},
            "total": sum(len(v) for v in pending_commands.values())
        })

@app.route('/command', methods=['POST'])
def receive_command():
    """接收来自Ground Agent的指令"""
    global pending_commands
    
    try:
        cmd = request.json
        target = cmd.get("target_agent", "")
        
        if not target:
            return jsonify({"error": "Missing target_agent"}), 400
        
        with command_lock:
            if target not in pending_commands:
                pending_commands[target] = []
            pending_commands[target].append(cmd)
        
        logger.info(f"收到指令: {cmd.get('action')} -> {target}")
        
        return jsonify({
            "status": "queued",
            "target_agent": target,
            "command_id": cmd.get("command_id", "unknown")
        })
        
    except Exception as e:
        logger.error(f"接收指令失败: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/reported', methods=['GET'])
def get_reported_faults():
    """获取最近上报的故障"""
    return jsonify({
        "detector_id": AGENT_ID,
        "reported_faults": reported_faults
    })

@app.route('/report/manual', methods=['POST'])
def manual_report():
    """手动触发故障上报"""
    report_faults_to_ground()
    return jsonify({
        "status": "reported",
        "fault_count": len(reported_faults)
    })

if __name__ == '__main__':
    logger.info(f"Detect Agent [{AGENT_ID}] - 地面站通信服务启动")
    logger.info(f"Ground Agent: {GROUND_AGENT_HOST}:{GROUND_AGENT_PORT}")
    
    # 启动通信循环
    comm_thread = threading.Thread(target=ground_communication_loop, daemon=True)
    comm_thread.start()
    
    app.run(host='0.0.0.0', port=5004, threaded=True)
