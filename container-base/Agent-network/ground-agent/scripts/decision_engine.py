#!/usr/bin/env python3
"""
Ground Agent - 故障决策引擎
接收Detect Agent的故障报告，使用AI模型生成处理指令
"""

import os
import json
import time
import uuid
from datetime import datetime
from flask import Flask, request, jsonify
from loguru import logger
import threading

# 可选：使用LLM进行决策
USE_LLM = os.environ.get("USE_LLM", "false").lower() == "true"

app = Flask(__name__)

# 配置
AGENT_ID = os.environ.get("AGENT_ID", "ground-station")

# 存储
fault_reports = []  # 收到的故障报告
generated_commands = {}  # {detector_id: [commands]}
decision_history = []  # 决策历史
MAX_HISTORY = 500

# 已连接的Detect Agent
connected_detectors = {}  # {detector_id: last_seen}

# AI模型
llm_model = None
llm_tokenizer = None

# 故障处理规则库
FAULT_HANDLING_RULES = {
    "cpu_usage": {
        "warning": {"action": "reduce_load", "parameters": {"level": "soft"}},
        "critical": {"action": "reduce_load", "parameters": {"level": "aggressive"}}
    },
    "memory_usage": {
        "warning": {"action": "clear_cache", "parameters": {}},
        "critical": {"action": "restart_service", "parameters": {"service_name": "memory_intensive"}}
    },
    "swap_usage": {
        "warning": {"action": "clear_cache", "parameters": {}},
        "critical": {"action": "reduce_load", "parameters": {"level": "memory"}}
    },
    "network_errors": {
        "warning": {"action": "health_check", "parameters": {}},
        "critical": {"action": "network_reset", "parameters": {}}
    },
    "network_drops": {
        "warning": {"action": "health_check", "parameters": {}},
        "critical": {"action": "network_reset", "parameters": {}}
    },
    "disk_usage": {
        "warning": {"action": "clear_cache", "parameters": {"target": "disk"}},
        "critical": {"action": "set_parameter", "parameters": {"name": "log_level", "value": "error"}}
    },
    "load_1m": {
        "warning": {"action": "reduce_load", "parameters": {"level": "soft"}},
        "critical": {"action": "reduce_load", "parameters": {"level": "aggressive"}}
    }
}

def load_llm_model():
    """加载LLM模型用于智能决策"""
    global llm_model, llm_tokenizer
    
    if not USE_LLM:
        logger.info("LLM模式未启用，使用规则决策")
        return False
    
    try:
        from transformers import AutoModelForCausalLM, AutoTokenizer
        import torch
        
        logger.info("正在加载Qwen决策模型...")
        model_name = "Qwen/Qwen2.5-0.5B-Instruct"
        
        llm_tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
        llm_model = AutoModelForCausalLM.from_pretrained(
            model_name,
            torch_dtype=torch.float32,
            device_map="cpu",
            trust_remote_code=True
        )
        logger.info("LLM模型加载完成")
        return True
        
    except Exception as e:
        logger.error(f"加载LLM模型失败: {e}")
        return False

def generate_command_with_llm(fault):
    """使用LLM生成处理指令"""
    global llm_model, llm_tokenizer
    
    if llm_model is None:
        return None
    
    try:
        import torch
        
        prompt = f"""你是卫星网络故障处理专家。根据以下故障信息，生成处理指令。

故障信息：
- 节点: {fault.get('agent_id')}
- 指标: {fault.get('metric')}
- 当前值: {fault.get('value')}
- 阈值: {fault.get('threshold')}
- 严重程度: {fault.get('severity')}

请生成处理指令，用JSON格式回复：
{{"action": "动作名称", "parameters": {{"参数名": "参数值"}}, "reason": "原因说明"}}

可用动作: restart_service, clear_cache, reduce_load, network_reset, health_check, set_parameter"""

        messages = [
            {"role": "system", "content": "你是卫星网络故障处理AI。请根据故障生成处理指令，用JSON格式回复。"},
            {"role": "user", "content": prompt}
        ]
        
        text = llm_tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = llm_tokenizer([text], return_tensors="pt")
        
        with torch.no_grad():
            outputs = llm_model.generate(**inputs, max_new_tokens=150, do_sample=False)
        
        response = llm_tokenizer.decode(outputs[0][inputs.input_ids.shape[1]:], skip_special_tokens=True)
        
        # 尝试解析JSON
        import re
        json_match = re.search(r'\{.*\}', response, re.DOTALL)
        if json_match:
            return json.loads(json_match.group())
            
    except Exception as e:
        logger.error(f"LLM决策失败: {e}")
    
    return None

def rule_based_decision(fault):
    """基于规则的故障处理决策"""
    metric = fault.get("metric", "")
    severity = fault.get("severity", "warning")
    
    if metric in FAULT_HANDLING_RULES:
        rule = FAULT_HANDLING_RULES[metric].get(severity)
        if rule:
            return {
                "action": rule["action"],
                "parameters": rule["parameters"].copy(),
                "reason": f"规则匹配: {metric} {severity}"
            }
    
    # 默认处理
    return {
        "action": "health_check",
        "parameters": {},
        "reason": f"未知故障类型: {metric}"
    }

def process_fault_report(report):
    """处理故障报告，生成处理指令"""
    global generated_commands, decision_history
    
    detector_id = report.get("detector_id", "unknown")
    faults = report.get("faults", [])
    
    # 更新连接状态
    connected_detectors[detector_id] = datetime.utcnow()
    
    commands = []
    
    for fault in faults:
        agent_id = fault.get("agent_id", "unknown")
        
        # 尝试LLM决策
        decision = None
        if USE_LLM and llm_model:
            decision = generate_command_with_llm(fault)
        
        # 回退到规则决策
        if not decision:
            decision = rule_based_decision(fault)
        
        # 生成指令
        command = {
            "command_id": str(uuid.uuid4())[:8],
            "target_agent": agent_id,
            "action": decision["action"],
            "parameters": decision["parameters"],
            "reason": decision.get("reason", ""),
            "fault_info": {
                "metric": fault.get("metric"),
                "value": fault.get("value"),
                "severity": fault.get("severity")
            },
            "timestamp": datetime.utcnow().isoformat() + "Z"
        }
        
        commands.append(command)
        
        # 记录决策历史
        decision_history.append({
            "decision_time": datetime.utcnow().isoformat(),
            "fault": fault,
            "command": command
        })
    
    # 存储待发送的指令
    if detector_id not in generated_commands:
        generated_commands[detector_id] = []
    generated_commands[detector_id].extend(commands)
    
    # 限制历史大小
    if len(decision_history) > MAX_HISTORY:
        decision_history = decision_history[-MAX_HISTORY:]
    
    logger.info(f"处理故障报告: {len(faults)} 个故障 -> {len(commands)} 个指令")
    
    return commands

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        "status": "healthy",
        "agent_id": AGENT_ID,
        "type": "ground-agent",
        "llm_enabled": USE_LLM,
        "llm_loaded": llm_model is not None,
        "connected_detectors": len(connected_detectors)
    })

@app.route('/report', methods=['POST'])
def receive_fault_report():
    """接收Detect Agent的故障报告"""
    try:
        report = request.json
        
        # 存储报告
        fault_reports.append({
            "report": report,
            "received_at": datetime.utcnow().isoformat()
        })
        if len(fault_reports) > MAX_HISTORY:
            fault_reports.pop(0)
        
        # 处理并生成指令
        commands = process_fault_report(report)
        
        return jsonify({
            "status": "processed",
            "fault_count": len(report.get("faults", [])),
            "commands_generated": len(commands)
        })
        
    except Exception as e:
        logger.error(f"处理故障报告失败: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/commands/<detector_id>', methods=['GET'])
def get_commands_for_detector(detector_id):
    """获取发给特定Detect Agent的指令"""
    commands = generated_commands.pop(detector_id, [])
    return jsonify({
        "ground_id": AGENT_ID,
        "detector_id": detector_id,
        "commands": commands
    })

@app.route('/commands/pending', methods=['GET'])
def get_pending_commands():
    """获取所有待发送的指令"""
    return jsonify({
        "pending": {k: len(v) for k, v in generated_commands.items()},
        "total": sum(len(v) for v in generated_commands.values())
    })

@app.route('/decisions', methods=['GET'])
def get_decision_history():
    """获取决策历史"""
    return jsonify({
        "ground_id": AGENT_ID,
        "total": len(decision_history),
        "history": decision_history[-50:]
    })

@app.route('/reports', methods=['GET'])
def get_fault_reports():
    """获取收到的故障报告"""
    return jsonify({
        "ground_id": AGENT_ID,
        "total": len(fault_reports),
        "reports": fault_reports[-20:]
    })

@app.route('/detectors', methods=['GET'])
def get_connected_detectors():
    """获取已连接的Detect Agent列表"""
    now = datetime.utcnow()
    detectors = []
    for detector_id, last_seen in connected_detectors.items():
        elapsed = (now - last_seen).total_seconds()
        detectors.append({
            "detector_id": detector_id,
            "last_seen": last_seen.isoformat(),
            "active": elapsed < 120
        })
    
    return jsonify({
        "ground_id": AGENT_ID,
        "detector_count": len(detectors),
        "detectors": detectors
    })

@app.route('/command/manual', methods=['POST'])
def manual_command():
    """手动发送指令"""
    try:
        data = request.json
        detector_id = data.get("detector_id", "")
        command = {
            "command_id": str(uuid.uuid4())[:8],
            "target_agent": data.get("target_agent", ""),
            "action": data.get("action", "health_check"),
            "parameters": data.get("parameters", {}),
            "reason": "手动指令",
            "timestamp": datetime.utcnow().isoformat() + "Z"
        }
        
        if detector_id not in generated_commands:
            generated_commands[detector_id] = []
        generated_commands[detector_id].append(command)
        
        return jsonify({
            "status": "queued",
            "command": command
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route('/rules', methods=['GET'])
def get_rules():
    """获取故障处理规则"""
    return jsonify(FAULT_HANDLING_RULES)

@app.route('/rules', methods=['PUT'])
def update_rules():
    """更新故障处理规则"""
    global FAULT_HANDLING_RULES
    try:
        new_rules = request.json
        FAULT_HANDLING_RULES.update(new_rules)
        return jsonify({"status": "updated", "rules": FAULT_HANDLING_RULES})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

if __name__ == '__main__':
    logger.info(f"Ground Agent [{AGENT_ID}] - 故障决策引擎启动")
    
    # 加载LLM模型
    if USE_LLM:
        load_llm_model()
    
    app.run(host='0.0.0.0', port=5005, threaded=True)
