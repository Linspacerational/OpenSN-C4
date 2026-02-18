#!/usr/bin/env python3
"""
Detect Agent - 指令分发服务
将来自Ground Agent的指令分发给各Light Agent
"""

import os
import json
import time
import requests
from datetime import datetime
from loguru import logger
import threading

# 配置
AGENT_ID = os.environ.get("AGENT_ID", "detect-unknown")
DISPATCH_INTERVAL = int(os.environ.get("DISPATCH_INTERVAL", "5"))
GROUND_COMM_PORT = 5004
STATUS_AGGREGATOR_PORT = 5003

# 指令执行结果
dispatch_results = []
MAX_RESULTS = 100

def get_active_agents():
    """获取活跃的Light Agent列表"""
    try:
        response = requests.get(f"http://127.0.0.1:{STATUS_AGGREGATOR_PORT}/agents", timeout=5)
        if response.status_code == 200:
            agents = response.json().get("agents", [])
            return {a["agent_id"]: a for a in agents if a.get("active", False)}
    except Exception as e:
        logger.error(f"获取Agent列表失败: {e}")
    return {}

def get_pending_commands():
    """获取待分发的指令"""
    try:
        response = requests.get(f"http://127.0.0.1:{GROUND_COMM_PORT}/commands/pending", timeout=5)
        if response.status_code == 200:
            return response.json().get("pending", {})
    except Exception as e:
        logger.error(f"获取待分发指令失败: {e}")
    return {}

def dispatch_command_to_agent(agent_id, agent_info, command):
    """向Light Agent发送指令"""
    global dispatch_results
    
    # 这里需要知道Light Agent的地址
    # 在实际部署中，可以从状态报告中获取，或通过网络发现
    # 简化起见，假设Light Agent通过容器名可访问
    
    result = {
        "command_id": command.get("command_id", "unknown"),
        "target_agent": agent_id,
        "action": command.get("action", "unknown"),
        "timestamp": datetime.utcnow().isoformat(),
        "status": "pending"
    }
    
    try:
        # 尝试直接连接到Light Agent
        # 使用agent_id作为hostname（在Docker网络中）
        light_agent_host = agent_id
        url = f"http://{light_agent_host}:5002/execute"
        
        response = requests.post(url, json=command, timeout=10)
        
        if response.status_code == 200:
            result["status"] = "success"
            result["response"] = response.json()
            logger.info(f"指令已分发: {command.get('action')} -> {agent_id}")
        else:
            result["status"] = "failed"
            result["error"] = f"HTTP {response.status_code}"
            logger.warning(f"指令分发失败: {agent_id} - {response.status_code}")
            
    except requests.exceptions.ConnectionError:
        result["status"] = "unreachable"
        result["error"] = "无法连接到目标Agent"
        logger.warning(f"无法连接到Agent: {agent_id}")
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)
        logger.error(f"指令分发异常: {e}")
    
    dispatch_results.append(result)
    if len(dispatch_results) > MAX_RESULTS:
        dispatch_results.pop(0)
    
    return result

def dispatch_loop():
    """指令分发循环"""
    while True:
        try:
            # 获取活跃的Agent
            active_agents = get_active_agents()
            
            if active_agents:
                # 检查每个Agent是否有待执行的指令
                for agent_id in active_agents.keys():
                    try:
                        # 从地面通信服务获取该Agent的指令
                        url = f"http://127.0.0.1:{GROUND_COMM_PORT}/commands/{agent_id}"
                        response = requests.get(url, timeout=5)
                        
                        if response.status_code == 200:
                            commands = response.json().get("commands", [])
                            for cmd in commands:
                                dispatch_command_to_agent(
                                    agent_id, 
                                    active_agents[agent_id], 
                                    cmd
                                )
                    except Exception as e:
                        logger.error(f"处理{agent_id}指令失败: {e}")
                        
        except Exception as e:
            logger.error(f"分发循环异常: {e}")
        
        time.sleep(DISPATCH_INTERVAL)

def main():
    logger.info(f"Detect Agent [{AGENT_ID}] - 指令分发服务启动")
    
    # 等待其他服务启动
    time.sleep(10)
    
    dispatch_loop()

if __name__ == '__main__':
    main()
