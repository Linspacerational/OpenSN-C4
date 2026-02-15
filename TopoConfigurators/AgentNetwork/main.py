#!/usr/bin/env python3
"""
Agent Network Topology Configurator
专门为卫星Agent网络设计的拓扑配置器

功能：
1. 管理Light Agent与Detect Agent的连接关系
2. 配置Agent环境变量（DETECT_AGENT_HOST等）
3. 处理星地链路的动态连接
4. 更新卫星位置信息
"""

import os
import sys
import json
import math
import time
from datetime import datetime
from loguru import logger

# 添加opensn SDK路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from opensn.operator.emulator_operator import EmulatorOperator
from opensn.model.instance import Instance
from opensn.model.position import Position

# 配置
OPENSN_HOST = os.environ.get("OPENSN_HOST", "127.0.0.1")
OPENSN_PORT = int(os.environ.get("OPENSN_PORT", "8080"))
UPDATE_INTERVAL = int(os.environ.get("UPDATE_INTERVAL", "10"))

# Agent类型
TYPE_DETECT_AGENT = "DetectAgent"
TYPE_LIGHT_AGENT = "LightAgent"
TYPE_GROUND_AGENT = "GroundAgent"

# 轨道计算参数
EARTH_RADIUS = 6371.0  # km


def calculate_position_from_tle(tle_data, time_now):
    """从TLE数据计算卫星位置（简化版）"""
    try:
        import ephem
        
        tle_0 = tle_data.get("TLE_0", "SAT")
        tle_1 = tle_data.get("TLE_1", "")
        tle_2 = tle_data.get("TLE_2", "")
        
        if not tle_1 or not tle_2:
            return None
        
        sat = ephem.readtle(tle_0, tle_1, tle_2)
        sat.compute(time_now)
        
        position = Position()
        position.latitude = float(sat.sublat)
        position.longitude = float(sat.sublong)
        position.altitude = float(sat.elevation) / 1000.0  # m -> km
        
        return position
        
    except Exception as e:
        logger.error(f"计算位置失败: {e}")
        return None


def get_detect_agent_for_light(light_instance, all_instances):
    """获取Light Agent所属的Detect Agent"""
    detect_agent_name = light_instance.extra.get("DetectAgent", "")
    
    for inst in all_instances.values():
        if inst.extra.get("TLE_0") == detect_agent_name:
            return inst
    
    return None


def generate_agent_config(instance, detect_agent=None, ground_agent=None):
    """生成Agent的配置信息"""
    config = {
        "agent_id": instance.instance_id,
        "agent_type": instance.type,
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
    
    if instance.type == TYPE_LIGHT_AGENT:
        if detect_agent:
            # 注入Detect Agent的连接信息
            config["detect_agent_host"] = detect_agent.instance_id
            config["detect_agent_port"] = 5003
    
    elif instance.type == TYPE_DETECT_AGENT:
        if ground_agent:
            config["ground_agent_host"] = ground_agent.instance_id
            config["ground_agent_port"] = 5005
        config["managed_agents"] = []
    
    elif instance.type == TYPE_GROUND_AGENT:
        config["connected_detectors"] = []
    
    return config


def update_agent_connections(cli, all_instances):
    """更新Agent之间的连接配置"""
    # 找出各类Agent
    detect_agents = {k: v for k, v in all_instances.items() if v.type == TYPE_DETECT_AGENT}
    light_agents = {k: v for k, v in all_instances.items() if v.type == TYPE_LIGHT_AGENT}
    ground_agents = {k: v for k, v in all_instances.items() if v.type == TYPE_GROUND_AGENT}
    
    # 获取第一个Ground Agent（简化处理）
    ground_agent = list(ground_agents.values())[0] if ground_agents else None
    
    # 更新Light Agent配置
    for light_id, light_inst in light_agents.items():
        detect_agent = get_detect_agent_for_light(light_inst, all_instances)
        config = generate_agent_config(light_inst, detect_agent=detect_agent)
        
        try:
            cli.put_instance_config(
                light_inst.node_index,
                light_inst.instance_id,
                json.dumps(config)
            )
            logger.debug(f"更新配置: {light_id} -> Detect: {detect_agent.instance_id if detect_agent else 'None'}")
        except Exception as e:
            logger.error(f"更新{light_id}配置失败: {e}")
    
    # 更新Detect Agent配置
    for detect_id, detect_inst in detect_agents.items():
        # 找出该Detect Agent管理的Light Agents
        managed = [
            lid for lid, linst in light_agents.items()
            if linst.extra.get("DetectAgent") == detect_inst.extra.get("TLE_0")
        ]
        
        config = generate_agent_config(detect_inst, ground_agent=ground_agent)
        config["managed_agents"] = managed
        
        try:
            cli.put_instance_config(
                detect_inst.node_index,
                detect_inst.instance_id,
                json.dumps(config)
            )
            logger.debug(f"更新配置: {detect_id}, 管理 {len(managed)} 个Light Agent")
        except Exception as e:
            logger.error(f"更新{detect_id}配置失败: {e}")
    
    # 更新Ground Agent配置
    for ground_id, ground_inst in ground_agents.items():
        config = generate_agent_config(ground_inst)
        config["connected_detectors"] = list(detect_agents.keys())
        
        try:
            cli.put_instance_config(
                ground_inst.node_index,
                ground_inst.instance_id,
                json.dumps(config)
            )
            logger.debug(f"更新Ground配置: {ground_id}, 连接 {len(detect_agents)} 个Detect Agent")
        except Exception as e:
            logger.error(f"更新{ground_id}配置失败: {e}")


def main():
    logger.info("=" * 60)
    logger.info("Agent Network Topology Configurator")
    logger.info(f"OpenSN: {OPENSN_HOST}:{OPENSN_PORT}")
    logger.info(f"更新间隔: {UPDATE_INTERVAL}秒")
    logger.info("=" * 60)
    
    # 连接OpenSN
    try:
        cli = EmulatorOperator(OPENSN_HOST, OPENSN_PORT)
        logger.info("已连接到OpenSN平台")
    except Exception as e:
        logger.error(f"无法连接到OpenSN: {e}")
        return
    
    # 主循环
    while True:
        try:
            # 获取所有节点
            node_list = cli.get_node_map()
            all_instances = {}
            
            for node_index, node in node_list.items():
                instance_map = cli.get_instance_map(node_index)
                for instance_id, instance in instance_map.items():
                    all_instances[instance_id] = instance
            
            if not all_instances:
                logger.warning("未找到任何实例，等待...")
                time.sleep(UPDATE_INTERVAL)
                continue
            
            # 统计
            detect_count = sum(1 for i in all_instances.values() if i.type == TYPE_DETECT_AGENT)
            light_count = sum(1 for i in all_instances.values() if i.type == TYPE_LIGHT_AGENT)
            ground_count = sum(1 for i in all_instances.values() if i.type == TYPE_GROUND_AGENT)
            
            logger.info(f"实例统计: Detect={detect_count}, Light={light_count}, Ground={ground_count}")
            
            # 更新位置
            time_now = datetime.utcnow()
            for instance_id, instance in all_instances.items():
                if instance.type in [TYPE_DETECT_AGENT, TYPE_LIGHT_AGENT]:
                    position = calculate_position_from_tle(instance.extra, time_now)
                    if position:
                        cli.put_position(instance_id, position)
                
                elif instance.type == TYPE_GROUND_AGENT:
                    # 地面站位置固定
                    position = Position()
                    position.latitude = float(instance.extra.get("Latitude", 0)) * math.pi / 180
                    position.longitude = float(instance.extra.get("Longitude", 0)) * math.pi / 180
                    position.altitude = float(instance.extra.get("Altitude", 0)) / 1000
                    cli.put_position(instance_id, position)
            
            # 更新Agent连接配置
            update_agent_connections(cli, all_instances)
            
            logger.debug(f"配置更新完成，等待{UPDATE_INTERVAL}秒...")
            
        except Exception as e:
            logger.error(f"主循环异常: {e}")
        
        time.sleep(UPDATE_INTERVAL)


if __name__ == "__main__":
    main()
