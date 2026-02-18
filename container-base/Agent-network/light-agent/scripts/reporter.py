#!/usr/bin/env python3
"""
Light Agent - 状态上报服务
定期向 Detect Agent 汇报自身状态
"""

import os
import json
import time
import requests
from datetime import datetime
from loguru import logger

# 配置
AGENT_ID = os.environ.get("AGENT_ID", "light-unknown")
DETECT_AGENT_HOST = os.environ.get("DETECT_AGENT_HOST", "")
DETECT_AGENT_PORT = int(os.environ.get("DETECT_AGENT_PORT", "5003"))
REPORT_INTERVAL = int(os.environ.get("REPORT_INTERVAL", "10"))
LOCAL_STATUS_PORT = 5001

def get_local_status():
    """从本地状态采集服务获取状态"""
    try:
        response = requests.get(
            f"http://127.0.0.1:{LOCAL_STATUS_PORT}/status",
            timeout=5
        )
        if response.status_code == 200:
            return response.json()
        else:
            logger.warning(f"获取本地状态失败: {response.status_code}")
            return None
    except Exception as e:
        logger.error(f"获取本地状态异常: {e}")
        return None

def report_to_detect_agent(status_data):
    """向Detect Agent发送状态报告"""
    if not DETECT_AGENT_HOST:
        logger.debug("未配置Detect Agent地址，跳过上报")
        return False
    
    try:
        url = f"http://{DETECT_AGENT_HOST}:{DETECT_AGENT_PORT}/report"
        response = requests.post(
            url,
            json=status_data,
            timeout=10,
            headers={"Content-Type": "application/json"}
        )
        
        if response.status_code == 200:
            logger.debug(f"状态上报成功")
            return True
        else:
            logger.warning(f"状态上报失败: {response.status_code}")
            return False
            
    except requests.exceptions.ConnectionError:
        logger.warning(f"无法连接到Detect Agent: {DETECT_AGENT_HOST}:{DETECT_AGENT_PORT}")
        return False
    except Exception as e:
        logger.error(f"状态上报异常: {e}")
        return False

def check_for_commands():
    """检查是否有待执行的指令（轮询模式）"""
    if not DETECT_AGENT_HOST:
        return
    
    try:
        url = f"http://{DETECT_AGENT_HOST}:{DETECT_AGENT_PORT}/commands/{AGENT_ID}"
        response = requests.get(url, timeout=5)
        
        if response.status_code == 200:
            commands = response.json().get("commands", [])
            for cmd in commands:
                # 转发到本地指令执行服务
                execute_url = "http://127.0.0.1:5002/execute"
                requests.post(execute_url, json=cmd, timeout=10)
                
    except Exception as e:
        logger.debug(f"检查指令异常: {e}")

def main():
    logger.info(f"Light Agent [{AGENT_ID}] - 状态上报服务启动")
    logger.info(f"Detect Agent: {DETECT_AGENT_HOST}:{DETECT_AGENT_PORT}")
    logger.info(f"上报间隔: {REPORT_INTERVAL}秒")
    
    # 等待其他服务启动
    time.sleep(5)
    
    consecutive_failures = 0
    
    while True:
        try:
            # 获取本地状态
            status_data = get_local_status()
            
            if status_data:
                # 添加额外信息
                status_data["detect_agent"] = DETECT_AGENT_HOST
                status_data["report_time"] = datetime.utcnow().isoformat() + "Z"
                
                # 上报状态
                success = report_to_detect_agent(status_data)
                
                if success:
                    consecutive_failures = 0
                else:
                    consecutive_failures += 1
                    
                # 检查待执行指令
                check_for_commands()
                
            else:
                logger.warning("无法获取本地状态")
                
        except Exception as e:
            logger.error(f"上报循环异常: {e}")
            consecutive_failures += 1
        
        # 如果连续失败太多次，增加等待时间
        if consecutive_failures > 5:
            wait_time = min(REPORT_INTERVAL * 2, 60)
            logger.warning(f"连续失败{consecutive_failures}次，等待{wait_time}秒")
        else:
            wait_time = REPORT_INTERVAL
            
        time.sleep(wait_time)

if __name__ == '__main__':
    main()
