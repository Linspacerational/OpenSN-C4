#!/usr/bin/env python3
"""
Light Agent - 指令执行服务
接收并执行来自Detect Agent的指令
"""

import os
import json
import subprocess
from datetime import datetime
from flask import Flask, request, jsonify
from loguru import logger

app = Flask(__name__)

AGENT_ID = os.environ.get("AGENT_ID", "light-unknown")

# 指令执行历史
command_history = []
MAX_HISTORY = 100

def execute_command(command_data):
    """执行指令"""
    action = command_data.get("action", "")
    params = command_data.get("parameters", {})
    command_id = command_data.get("command_id", "unknown")
    
    result = {
        "command_id": command_id,
        "action": action,
        "status": "unknown",
        "message": "",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
    
    try:
        if action == "restart_service":
            service_name = params.get("service_name", "")
            logger.info(f"执行重启服务: {service_name}")
            # 模拟重启服务
            result["status"] = "success"
            result["message"] = f"服务 {service_name} 已重启"
            
        elif action == "clear_cache":
            logger.info("执行清理缓存")
            # 清理系统缓存
            subprocess.run(["sync"], check=True)
            result["status"] = "success"
            result["message"] = "缓存已清理"
            
        elif action == "reduce_load":
            logger.info("执行负载降低")
            # 模拟降低负载
            result["status"] = "success"
            result["message"] = "已启动负载降低措施"
            
        elif action == "network_reset":
            logger.info("执行网络重置")
            # 模拟网络重置
            result["status"] = "success"
            result["message"] = "网络连接已重置"
            
        elif action == "health_check":
            logger.info("执行健康检查")
            result["status"] = "success"
            result["message"] = "节点健康"
            
        elif action == "set_parameter":
            param_name = params.get("name", "")
            param_value = params.get("value", "")
            logger.info(f"设置参数: {param_name}={param_value}")
            result["status"] = "success"
            result["message"] = f"参数 {param_name} 已设置为 {param_value}"
            
        elif action == "execute_script":
            script = params.get("script", "echo 'no script'")
            logger.info(f"执行脚本: {script[:50]}...")
            # 安全限制：只允许特定命令
            if script.startswith("echo") or script.startswith("date"):
                output = subprocess.check_output(script, shell=True, text=True)
                result["status"] = "success"
                result["message"] = output.strip()
            else:
                result["status"] = "rejected"
                result["message"] = "脚本被安全策略拒绝"
                
        else:
            result["status"] = "unknown_action"
            result["message"] = f"未知指令: {action}"
            
    except Exception as e:
        logger.error(f"执行指令失败: {e}")
        result["status"] = "error"
        result["message"] = str(e)
    
    # 记录历史
    command_history.append(result)
    if len(command_history) > MAX_HISTORY:
        command_history.pop(0)
    
    return result

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        "status": "healthy",
        "agent_id": AGENT_ID,
        "service": "command_executor"
    })

@app.route('/execute', methods=['POST'])
def handle_execute():
    """接收并执行指令"""
    try:
        command_data = request.json
        logger.info(f"收到指令: {command_data.get('action', 'unknown')}")
        
        result = execute_command(command_data)
        
        if result["status"] == "success":
            return jsonify(result), 200
        elif result["status"] == "rejected":
            return jsonify(result), 403
        else:
            return jsonify(result), 400
            
    except Exception as e:
        logger.error(f"处理指令失败: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/commands/history', methods=['GET'])
def get_command_history():
    """获取指令执行历史"""
    return jsonify({
        "agent_id": AGENT_ID,
        "count": len(command_history),
        "history": command_history[-20:]
    })

@app.route('/commands/pending', methods=['GET'])
def get_pending_commands():
    """获取待执行指令（用于轮询模式）"""
    # 在实际实现中，这里可以从队列中获取待执行指令
    return jsonify({
        "agent_id": AGENT_ID,
        "pending": []
    })

if __name__ == '__main__':
    logger.info(f"Light Agent [{AGENT_ID}] - 指令执行服务启动")
    app.run(host='0.0.0.0', port=5002, threaded=True)
