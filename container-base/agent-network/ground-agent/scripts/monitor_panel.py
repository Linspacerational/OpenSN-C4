#!/usr/bin/env python3
"""
Ground Agent - 监控面板
提供Web界面查看整个卫星网络的状态
"""

import os
import json
import requests
from datetime import datetime
from flask import Flask, jsonify, render_template_string
from loguru import logger

app = Flask(__name__)

AGENT_ID = os.environ.get("AGENT_ID", "ground-station")
DECISION_ENGINE_PORT = 5005

# HTML模板
DASHBOARD_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>卫星Agent网络监控面板</title>
    <meta charset="utf-8">
    <meta http-equiv="refresh" content="10">
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; background: #1a1a2e; color: #eee; }
        .header { text-align: center; padding: 20px; background: #16213e; border-radius: 10px; margin-bottom: 20px; }
        .container { display: flex; flex-wrap: wrap; gap: 20px; }
        .card { background: #0f3460; border-radius: 10px; padding: 15px; min-width: 300px; flex: 1; }
        .card h3 { color: #e94560; margin-top: 0; }
        .status-ok { color: #4ecca3; }
        .status-warning { color: #ffc107; }
        .status-error { color: #e94560; }
        table { width: 100%; border-collapse: collapse; margin-top: 10px; }
        th, td { padding: 8px; text-align: left; border-bottom: 1px solid #333; }
        th { background: #16213e; }
        .fault-item { background: #1a1a2e; padding: 10px; margin: 5px 0; border-radius: 5px; border-left: 3px solid #e94560; }
        .command-item { background: #1a1a2e; padding: 10px; margin: 5px 0; border-radius: 5px; border-left: 3px solid #4ecca3; }
        .refresh-btn { background: #e94560; color: white; padding: 10px 20px; border: none; border-radius: 5px; cursor: pointer; }
    </style>
</head>
<body>
    <div class="header">
        <h1>🛰️ 卫星Agent网络监控面板</h1>
        <p>Ground Station: {{ ground_id }} | 更新时间: {{ update_time }}</p>
        <button class="refresh-btn" onclick="location.reload()">刷新</button>
    </div>
    
    <div class="container">
        <div class="card">
            <h3>📡 Detect Agent 状态</h3>
            <table>
                <tr><th>Detector ID</th><th>状态</th><th>最后通信</th></tr>
                {% for detector in detectors %}
                <tr>
                    <td>{{ detector.detector_id }}</td>
                    <td class="{{ 'status-ok' if detector.active else 'status-error' }}">
                        {{ '在线' if detector.active else '离线' }}
                    </td>
                    <td>{{ detector.last_seen }}</td>
                </tr>
                {% endfor %}
            </table>
        </div>
        
        <div class="card">
            <h3>⚠️ 最近故障报告</h3>
            {% for report in recent_faults %}
            <div class="fault-item">
                <strong>{{ report.agent_id }}</strong> - {{ report.metric }}<br>
                值: {{ report.value }} | 严重程度: 
                <span class="{{ 'status-warning' if report.severity == 'warning' else 'status-error' }}">
                    {{ report.severity }}
                </span>
            </div>
            {% endfor %}
            {% if not recent_faults %}
            <p class="status-ok">暂无故障报告</p>
            {% endif %}
        </div>
        
        <div class="card">
            <h3>📋 最近决策</h3>
            {% for decision in recent_decisions %}
            <div class="command-item">
                <strong>{{ decision.command.target_agent }}</strong><br>
                动作: {{ decision.command.action }}<br>
                原因: {{ decision.command.reason }}
            </div>
            {% endfor %}
            {% if not recent_decisions %}
            <p>暂无决策记录</p>
            {% endif %}
        </div>
        
        <div class="card">
            <h3>📊 统计信息</h3>
            <table>
                <tr><td>连接的Detect Agent</td><td>{{ stats.detector_count }}</td></tr>
                <tr><td>总故障报告数</td><td>{{ stats.total_reports }}</td></tr>
                <tr><td>总决策数</td><td>{{ stats.total_decisions }}</td></tr>
                <tr><td>待发送指令</td><td>{{ stats.pending_commands }}</td></tr>
            </table>
        </div>
    </div>
    
    <div class="container" style="margin-top: 20px;">
        <div class="card" style="width: 100%;">
            <h3>🔧 API 端点</h3>
            <table>
                <tr><th>端点</th><th>说明</th></tr>
                <tr><td>GET /api/health</td><td>健康检查</td></tr>
                <tr><td>GET /api/detectors</td><td>获取Detect Agent列表</td></tr>
                <tr><td>GET /api/faults</td><td>获取故障报告</td></tr>
                <tr><td>GET /api/decisions</td><td>获取决策历史</td></tr>
                <tr><td>POST /api/command</td><td>手动发送指令</td></tr>
            </table>
        </div>
    </div>
</body>
</html>
"""

def get_from_decision_engine(endpoint):
    """从决策引擎获取数据"""
    try:
        response = requests.get(f"http://127.0.0.1:{DECISION_ENGINE_PORT}{endpoint}", timeout=5)
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        logger.error(f"获取数据失败: {e}")
    return {}

@app.route('/')
def dashboard():
    """监控面板首页"""
    detectors = get_from_decision_engine("/detectors").get("detectors", [])
    reports = get_from_decision_engine("/reports").get("reports", [])
    decisions = get_from_decision_engine("/decisions").get("history", [])
    pending = get_from_decision_engine("/commands/pending")
    
    # 提取最近的故障
    recent_faults = []
    for r in reports[-5:]:
        for f in r.get("report", {}).get("faults", []):
            recent_faults.append(f)
    
    stats = {
        "detector_count": len(detectors),
        "total_reports": len(reports),
        "total_decisions": len(decisions),
        "pending_commands": pending.get("total", 0)
    }
    
    return render_template_string(
        DASHBOARD_HTML,
        ground_id=AGENT_ID,
        update_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        detectors=detectors,
        recent_faults=recent_faults[-10:],
        recent_decisions=decisions[-5:],
        stats=stats
    )

@app.route('/api/health')
def api_health():
    return jsonify({"status": "healthy", "service": "monitor_panel"})

@app.route('/api/detectors')
def api_detectors():
    return jsonify(get_from_decision_engine("/detectors"))

@app.route('/api/faults')
def api_faults():
    return jsonify(get_from_decision_engine("/reports"))

@app.route('/api/decisions')
def api_decisions():
    return jsonify(get_from_decision_engine("/decisions"))

@app.route('/api/command', methods=['POST'])
def api_command():
    """转发手动指令到决策引擎"""
    try:
        from flask import request
        response = requests.post(
            f"http://127.0.0.1:{DECISION_ENGINE_PORT}/command/manual",
            json=request.json,
            timeout=10
        )
        return jsonify(response.json()), response.status_code
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    logger.info(f"Ground Agent [{AGENT_ID}] - 监控面板启动")
    app.run(host='0.0.0.0', port=5006, threaded=True)
