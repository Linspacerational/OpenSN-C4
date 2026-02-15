#!/usr/bin/env python3
"""
Detect Agent - 故障检测服务
使用AI模型分析Light Agent的状态，检测潜在故障
"""

import os
import json
import time
import requests
import numpy as np
from datetime import datetime
from flask import Flask, request, jsonify
from loguru import logger
import threading

# 可选：使用transformers加载LLM进行高级分析
USE_LLM = os.environ.get("USE_LLM", "false").lower() == "true"

app = Flask(__name__)

# 配置
AGENT_ID = os.environ.get("AGENT_ID", "detect-unknown")
DETECTION_INTERVAL = int(os.environ.get("DETECTION_INTERVAL", "15"))
STATUS_AGGREGATOR_PORT = 5003

# 故障阈值配置
THRESHOLDS = {
    "cpu_usage": {"warning": 80, "critical": 95},
    "memory_usage": {"warning": 85, "critical": 95},
    "swap_usage": {"warning": 50, "critical": 80},
    "disk_usage": {"warning": 85, "critical": 95},
    "network_errors": {"warning": 100, "critical": 1000},
    "network_drops": {"warning": 50, "critical": 500},
    "load_1m": {"warning": 4.0, "critical": 8.0}
}

# 存储检测到的故障
detected_faults = []
fault_history = []
MAX_HISTORY = 200

# AI模型（如果启用）
llm_model = None
llm_tokenizer = None

def load_llm_model():
    """加载LLM模型用于高级故障分析"""
    global llm_model, llm_tokenizer
    
    if not USE_LLM:
        logger.info("LLM模式未启用，使用规则检测")
        return False
    
    try:
        from transformers import AutoModelForCausalLM, AutoTokenizer
        import torch
        
        logger.info("正在加载Qwen故障分析模型...")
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

def analyze_with_llm(metrics_summary):
    """使用LLM进行高级故障分析"""
    global llm_model, llm_tokenizer
    
    if llm_model is None:
        return None
    
    try:
        import torch
        
        prompt = f"""你是一个卫星网络故障分析专家。请分析以下节点监控数据，判断是否存在故障风险：

监控数据摘要：
{json.dumps(metrics_summary, ensure_ascii=False, indent=2)}

请简要分析：
1. 是否存在异常？
2. 如果有，可能的原因是什么？
3. 建议采取什么措施？

请用JSON格式回复：{{"has_fault": true/false, "severity": "normal/warning/critical", "analysis": "分析内容", "suggestion": "建议措施"}}"""

        messages = [
            {"role": "system", "content": "你是卫星网络故障分析AI。请用JSON格式回复。"},
            {"role": "user", "content": prompt}
        ]
        
        text = llm_tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = llm_tokenizer([text], return_tensors="pt")
        
        with torch.no_grad():
            outputs = llm_model.generate(**inputs, max_new_tokens=200, do_sample=False)
        
        response = llm_tokenizer.decode(outputs[0][inputs.input_ids.shape[1]:], skip_special_tokens=True)
        
        # 尝试解析JSON
        try:
            # 提取JSON部分
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
        except:
            pass
        
        return {"raw_response": response}
        
    except Exception as e:
        logger.error(f"LLM分析失败: {e}")
        return None

def rule_based_detection(metrics):
    """基于规则的故障检测"""
    faults = []
    agent_id = metrics.get("agent_id", "unknown")
    
    for metric_name, thresholds in THRESHOLDS.items():
        value = metrics.get(metric_name)
        if value is None:
            continue
        
        severity = "normal"
        if value >= thresholds["critical"]:
            severity = "critical"
        elif value >= thresholds["warning"]:
            severity = "warning"
        
        if severity != "normal":
            faults.append({
                "agent_id": agent_id,
                "metric": metric_name,
                "value": value,
                "threshold": thresholds[severity],
                "severity": severity,
                "timestamp": datetime.utcnow().isoformat() + "Z"
            })
    
    return faults

def get_all_metrics():
    """从状态聚合服务获取所有指标"""
    try:
        response = requests.get(
            f"http://127.0.0.1:{STATUS_AGGREGATOR_PORT}/metrics/all",
            timeout=5
        )
        if response.status_code == 200:
            return response.json().get("metrics", [])
    except Exception as e:
        logger.error(f"获取指标失败: {e}")
    return []

def perform_detection():
    """执行故障检测"""
    global detected_faults, fault_history
    
    metrics_list = get_all_metrics()
    if not metrics_list:
        return
    
    new_faults = []
    
    for metrics in metrics_list:
        # 规则检测
        rule_faults = rule_based_detection(metrics)
        new_faults.extend(rule_faults)
    
    # LLM增强分析（如果启用且有警告/严重故障）
    if USE_LLM and llm_model and any(f["severity"] in ["warning", "critical"] for f in new_faults):
        llm_result = analyze_with_llm({
            "faults": new_faults,
            "metrics_count": len(metrics_list)
        })
        if llm_result:
            for fault in new_faults:
                fault["llm_analysis"] = llm_result
    
    # 更新故障列表
    detected_faults = new_faults
    
    # 记录历史
    if new_faults:
        fault_history.extend(new_faults)
        if len(fault_history) > MAX_HISTORY:
            fault_history = fault_history[-MAX_HISTORY:]
        
        # 记录日志
        critical_count = sum(1 for f in new_faults if f["severity"] == "critical")
        warning_count = sum(1 for f in new_faults if f["severity"] == "warning")
        if critical_count > 0:
            logger.error(f"检测到 {critical_count} 个严重故障, {warning_count} 个警告")
        elif warning_count > 0:
            logger.warning(f"检测到 {warning_count} 个警告")

def detection_loop():
    """检测循环"""
    while True:
        try:
            perform_detection()
        except Exception as e:
            logger.error(f"检测循环异常: {e}")
        time.sleep(DETECTION_INTERVAL)

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        "status": "healthy",
        "agent_id": AGENT_ID,
        "service": "fault_detector",
        "llm_enabled": USE_LLM,
        "llm_loaded": llm_model is not None
    })

@app.route('/faults', methods=['GET'])
def get_faults():
    """获取当前检测到的故障"""
    return jsonify({
        "detector_id": AGENT_ID,
        "timestamp": datetime.utcnow().isoformat(),
        "fault_count": len(detected_faults),
        "faults": detected_faults
    })

@app.route('/faults/history', methods=['GET'])
def get_fault_history():
    """获取故障历史"""
    return jsonify({
        "detector_id": AGENT_ID,
        "total_count": len(fault_history),
        "history": fault_history[-50:]
    })

@app.route('/faults/critical', methods=['GET'])
def get_critical_faults():
    """获取严重故障"""
    critical = [f for f in detected_faults if f["severity"] == "critical"]
    return jsonify({
        "detector_id": AGENT_ID,
        "critical_count": len(critical),
        "faults": critical
    })

@app.route('/analyze', methods=['POST'])
def manual_analyze():
    """手动触发分析"""
    try:
        perform_detection()
        return jsonify({
            "status": "completed",
            "fault_count": len(detected_faults),
            "faults": detected_faults
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/thresholds', methods=['GET'])
def get_thresholds():
    """获取故障阈值配置"""
    return jsonify(THRESHOLDS)

@app.route('/thresholds', methods=['PUT'])
def update_thresholds():
    """更新故障阈值"""
    global THRESHOLDS
    try:
        new_thresholds = request.json
        THRESHOLDS.update(new_thresholds)
        return jsonify({"status": "updated", "thresholds": THRESHOLDS})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

if __name__ == '__main__':
    logger.info(f"Detect Agent [{AGENT_ID}] - 故障检测服务启动")
    
    # 加载LLM模型
    if USE_LLM:
        load_llm_model()
    
    # 启动检测循环
    detection_thread = threading.Thread(target=detection_loop, daemon=True)
    detection_thread.start()
    
    app.run(host='0.0.0.0', port=5000, threaded=True)
