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
from opensn.model.link import LinkBase, EndInfo, create_new_link

# 配置
OPENSN_HOST = os.environ.get("OPENSN_HOST", "127.0.0.1")
OPENSN_PORT = int(os.environ.get("OPENSN_PORT", "8888"))
UPDATE_INTERVAL = int(os.environ.get("UPDATE_INTERVAL", "10"))

# Agent类型
TYPE_DETECT_AGENT = "DetectAgent"
TYPE_LIGHT_AGENT = "LightAgent"
TYPE_GROUND_AGENT = "GroundAgent"

# 轨道计算参数
EARTH_RADIUS = 6371.0  # km


def calculate_agent_position(instance_id, instance_type, extra, time_now, all_instances=None):
    """根据Agent类型和索引计算位置（不依赖TLE）
    
    位置分配策略：
    - GroundAgent: 固定地面位置（从extra读取Latitude/Longitude/Altitude）
    - DetectAgent: 高轨道卫星, 均匀分布在赤道上空（高度800km）
    - LightAgent: 围绕其DetectAgent分布，形成星座（高度550km）
    """
    position = Position()
    
    try:
        if instance_type == TYPE_GROUND_AGENT:
            # 地面站：固定位置
            lat_deg = float(extra.get("Latitude", 39.9))  # 默认北京
            lon_deg = float(extra.get("Longitude", 116.4))
            alt_km = float(extra.get("Altitude", 0)) / 1000
            
            position.latitude = lat_deg * math.pi / 180
            position.longitude = lon_deg * math.pi / 180
            position.altitude = alt_km
            return position
        
        # 从extra的TLE_0或名称字段提取索引
        agent_name = extra.get("TLE_0", "") or extra.get("Name", instance_id)
        
        if instance_type == TYPE_DETECT_AGENT:
            # DetectAgent: 高轨道，从名称或顺序索引
            agent_index = 0
            # 尝试从名称如 "DetectAgent_1" 提取
            for part in agent_name.replace("-", "_").split("_"):
                if part.isdigit():
                    agent_index = int(part) - 1
                    break
            
            # 如果没从名称提取到，使用all_instances中的顺序索引
            if agent_index == 0 and all_instances:
                detect_list = sorted([k for k, v in all_instances.items() if v.type == TYPE_DETECT_AGENT])
                if instance_id in detect_list:
                    agent_index = detect_list.index(instance_id)
            
            # 计算DetectAgent数量用于均匀分布
            detect_count = 2  # 默认值
            if all_instances:
                detect_count = max(1, sum(1 for i in all_instances.values() if i.type == TYPE_DETECT_AGENT))
            
            # 轨道参数
            orbital_period = 6000  # 轨道周期（秒），约100分钟
            altitude = 800.0  # km
            inclination = 45 * math.pi / 180  # 45度倾角
            
            # 基于时间的轨道运动
            seconds = time_now.timestamp() % orbital_period
            mean_anomaly = (2 * math.pi * seconds / orbital_period)
            
            # 每个DetectAgent在不同轨道平面（升交点赤经不同）
            raan = (agent_index / detect_count) * 2 * math.pi
            
            # 计算位置
            latitude = math.asin(math.sin(inclination) * math.sin(mean_anomaly))
            
            # 考虑轨道平面和地球自转
            earth_rotation = (time_now.timestamp() % 86400) / 86400 * 2 * math.pi
            longitude = raan + math.atan2(
                math.cos(inclination) * math.sin(mean_anomaly),
                math.cos(mean_anomaly)
            ) - earth_rotation
            
            # 归一化经度
            while longitude > math.pi:
                longitude -= 2 * math.pi
            while longitude < -math.pi:
                longitude += 2 * math.pi
            
            position.latitude = latitude
            position.longitude = longitude
            position.altitude = altitude
            return position
        
        elif instance_type == TYPE_LIGHT_AGENT:
            # LightAgent: 围绕DetectAgent分布
            detect_idx = 0
            light_idx = 0
            
            # 从extra中获取所属的DetectAgent名称
            detect_agent_name = extra.get("DetectAgent", "")
            if detect_agent_name:
                # 从DetectAgent名称提取索引  
                for part in detect_agent_name.replace("-", "_").split("_"):
                    if part.isdigit():
                        detect_idx = int(part) - 1
                        break
            
            # 尝试从名称提取light索引
            for part in agent_name.replace("-", "_").split("_"):
                if part.isdigit():
                    light_idx = int(part) - 1
                    break
            
            # 如果没提取到，使用hash作为索引
            if light_idx == 0:
                light_idx = hash(instance_id) % 100
            
            # 轨道参数
            orbital_period = 5400  # 轨道周期（秒），约90分钟（LEO）
            altitude = 550.0  # km
            inclination = 53 * math.pi / 180  # 53度倾角（类似Starlink）
            
            # 基于时间的轨道运动
            seconds = time_now.timestamp() % orbital_period
            # 每个Light Agent有相位偏移
            phase_offset = (light_idx % 6) * (2 * math.pi / 6)
            mean_anomaly = (2 * math.pi * seconds / orbital_period) + phase_offset
            
            # 轨道平面基于所属DetectAgent
            raan = (detect_idx / 2) * math.pi + (light_idx // 6) * 0.2
            
            # 计算位置
            latitude = math.asin(math.sin(inclination) * math.sin(mean_anomaly))
            
            earth_rotation = (time_now.timestamp() % 86400) / 86400 * 2 * math.pi
            longitude = raan + math.atan2(
                math.cos(inclination) * math.sin(mean_anomaly),
                math.cos(mean_anomaly)
            ) - earth_rotation
            
            while longitude > math.pi:
                longitude -= 2 * math.pi
            while longitude < -math.pi:
                longitude += 2 * math.pi
            
            position.latitude = latitude
            position.longitude = longitude
            position.altitude = altitude
            return position
        
    except Exception as e:
        logger.error(f"计算位置失败 {instance_id}: {e}")
    
    return None


def setup_agent_links(cli, all_instances, existing_links):
    """设置Agent之间的链路关系
    
    链路结构：
    - LightAgent -> DetectAgent (光子上传，星间链路)
    - DetectAgent -> GroundAgent (数据下载，星地链路)
    
    返回：更新后的链路集合
    """
    created_links = set(existing_links)
    
    # 分类实例
    light_agents = {k: v for k, v in all_instances.items() if v.type == TYPE_LIGHT_AGENT}
    detect_agents = {k: v for k, v in all_instances.items() if v.type == TYPE_DETECT_AGENT}
    ground_agents = {k: v for k, v in all_instances.items() if v.type == TYPE_GROUND_AGENT}
    
    # 创建 LightAgent -> DetectAgent 链路
    for light_id, light_inst in light_agents.items():
        detect_agent = get_detect_agent_for_light(light_inst, all_instances)
        if detect_agent:
            link_key = f"{light_id}-{detect_agent.instance_id}"
            if link_key not in created_links:
                try:
                    links = create_new_link(
                        node_index1=light_inst.node_index,
                        instance_id1=light_id,
                        instance_type1=TYPE_LIGHT_AGENT,
                        node_index2=detect_agent.node_index,
                        instance_id2=detect_agent.instance_id,
                        instance_type2=TYPE_DETECT_AGENT,
                        link_type="vlink",  # 虚拟链路
                        init_parameter={"connect": 1, "delay": 5, "bandwidth": 100000, "loss": 0}
                    )
                    for link in links:
                        cli.put_link(link)
                    created_links.add(link_key)
                    logger.info(f"创建链路: {light_id[:8]} -> {detect_agent.instance_id[:8]} (ISL)")
                except Exception as e:
                    logger.error(f"创建链路失败 {light_id}: {e}")
    
    # 创建 DetectAgent -> GroundAgent 链路
    ground_agent = list(ground_agents.values())[0] if ground_agents else None
    if ground_agent:
        for detect_id, detect_inst in detect_agents.items():
            link_key = f"{detect_id}-{ground_agent.instance_id}"
            if link_key not in created_links:
                try:
                    links = create_new_link(
                        node_index1=detect_inst.node_index,
                        instance_id1=detect_id,
                        instance_type1=TYPE_DETECT_AGENT,
                        node_index2=ground_agent.node_index,
                        instance_id2=ground_agent.instance_id,
                        instance_type2=TYPE_GROUND_AGENT,
                        link_type="vlink",  # 虚拟链路
                        init_parameter={"connect": 1, "delay": 20, "bandwidth": 50000, "loss": 0}
                    )
                    for link in links:
                        cli.put_link(link)
                    created_links.add(link_key)
                    logger.info(f"创建链路: {detect_id[:8]} -> {ground_agent.instance_id[:8]} (GSL)")
                except Exception as e:
                    logger.error(f"创建链路失败 {detect_id}: {e}")
    
    return created_links


def update_link_parameters(cli, node_list):
    """更新所有链路的参数，确保connect=1使链路在WebUI中显示"""
    for node_index in node_list:
        try:
            links = cli.get_link_map(node_index)
            for link_id, link in links.items():
                # 设置链路参数: connect=1 使链路可见
                parameter = {
                    "connect": 1,
                    "delay": 10,
                    "bandwidth": 100000,
                    "loss": 0
                }
                cli.put_link_parameter(node_index, link_id, parameter)
            if links:
                logger.debug(f"更新 node_{node_index} 的 {len(links)} 条链路参数")
        except Exception as e:
            logger.error(f"更新链路参数失败 node_{node_index}: {e}")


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
    
    # 已创建的链路集合（避免重复创建）
    created_links = set()
    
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
            
            # 设置Agent之间的链路
            created_links = setup_agent_links(cli, all_instances, created_links)
            
            # 更新链路参数（确保connect=1使链路在3D视图中显示）
            update_link_parameters(cli, node_list)
            
            # 更新位置
            time_now = datetime.utcnow()
            for instance_id, instance in all_instances.items():
                position = calculate_agent_position(
                    instance_id, 
                    instance.type, 
                    instance.extra, 
                    time_now,
                    all_instances
                )
                if position:
                    cli.put_position(instance_id, position)
                    lat_deg = position.latitude * 180 / math.pi
                    lon_deg = position.longitude * 180 / math.pi
                    logger.debug(f"位置更新: {instance_id} -> lat={lat_deg:.2f}°, lon={lon_deg:.2f}°, alt={position.altitude:.0f}km")
            
            # 更新Agent连接配置
            update_agent_connections(cli, all_instances)
            
            logger.debug(f"配置更新完成，等待{UPDATE_INTERVAL}秒...")
            
        except Exception as e:
            logger.error(f"主循环异常: {e}")
        
        time.sleep(UPDATE_INTERVAL)


if __name__ == "__main__":
    main()
