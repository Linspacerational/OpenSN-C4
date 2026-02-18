# 卫星Agent网络设计文档

## 1. 网络架构

```
                    ┌─────────────────────────────────────────────────────────────┐
                    │                      轨道面 1 (Orbit 1)                      │
                    │  ┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐   │
                    │  │ Light-1 │◄──►│Detect-1 │◄──►│ Light-2 │◄──►│ Light-3 │   │
                    │  └─────────┘    └────┬────┘    └─────────┘    └─────────┘   │
                    └──────────────────────│──────────────────────────────────────┘
                                           │ 跨轨道链路
                    ┌──────────────────────│──────────────────────────────────────┐
                    │                      │      轨道面 2 (Orbit 2)               │
                    │  ┌─────────┐    ┌────▼────┐    ┌─────────┐    ┌─────────┐   │
                    │  │ Light-4 │◄──►│Detect-2 │◄──►│ Light-5 │◄──►│ Light-6 │   │
                    │  └─────────┘    └────┬────┘    └─────────┘    └─────────┘   │
                    └──────────────────────│──────────────────────────────────────┘
                                           │ 星地链路
                              ┌────────────▼────────────┐
                              │    Ground Agent (地面站)  │
                              │    故障决策处理中心         │
                              └─────────────────────────┘
```

## 2. 节点类型

### 2.1 Light Agent (轻量节点)
- **数量**: 6个 (每轨道3个)
- **功能**:
  - 采集自身系统信息 (CPU、内存、网络状态)
  - 定期向所属 Detect Agent 汇报
  - 执行 Detect Agent 下发的指令
- **镜像**: `light-agent`

### 2.2 Detect Agent (检测节点/主干节点)
- **数量**: 2个 (每轨道1个)
- **功能**:
  - 接收管辖范围内 Light Agent 的监控数据
  - 运行故障检测模型 (Qwen 0.5B)
  - 检测到异常时向 Ground Agent 报告
  - 转发 Ground Agent 的处理指令给 Light Agent
  - 与其他 Detect Agent 互联形成骨干网
- **镜像**: `detect-agent`

### 2.3 Ground Agent (地面决策站)
- **数量**: 1个
- **功能**:
  - 接收 Detect Agent 的故障报告
  - 运行故障处理决策模型
  - 生成处理指令下发给 Detect Agent
- **镜像**: `ground-agent`

## 3. 通信协议

### 3.1 Light Agent → Detect Agent (状态上报)
```json
{
  "type": "status_report",
  "agent_id": "light-1",
  "timestamp": "2026-02-16T00:00:00Z",
  "metrics": {
    "cpu_usage": 45.2,
    "memory_usage": 62.1,
    "swap_usage": 10.5,
    "network_rx_bytes": 1024000,
    "network_tx_bytes": 512000,
    "network_latency_ms": 25.3,
    "packet_loss_rate": 0.01
  }
}
```

### 3.2 Detect Agent → Ground Agent (故障报告)
```json
{
  "type": "fault_report",
  "detector_id": "detect-1",
  "timestamp": "2026-02-16T00:00:00Z",
  "fault_info": {
    "affected_agent": "light-2",
    "fault_type": "high_cpu",
    "severity": "warning",
    "description": "CPU使用率持续高于90%",
    "metrics_snapshot": {...}
  }
}
```

### 3.3 Ground Agent → Detect Agent (处理指令)
```json
{
  "type": "command",
  "command_id": "cmd-001",
  "target_agent": "light-2",
  "action": "restart_service",
  "parameters": {
    "service_name": "data_processor",
    "delay_seconds": 5
  }
}
```

### 3.4 Detect Agent → Light Agent (执行指令)
```json
{
  "type": "execute",
  "command_id": "cmd-001",
  "action": "restart_service",
  "parameters": {...}
}
```

## 4. 端口规划

| 节点类型 | 服务端口 | 用途 |
|---------|---------|------|
| Light Agent | 5001 | 状态采集API |
| Light Agent | 5002 | 指令接收API |
| Detect Agent | 5000 | AI模型推理 |
| Detect Agent | 5003 | 状态聚合API |
| Detect Agent | 5004 | 与Ground通信 |
| Ground Agent | 5005 | 故障决策API |
| Ground Agent | 5006 | 监控面板 |

## 5. 拓扑配置

### 演示规模
- 2个轨道面
- 每轨道4颗卫星 (1 Detect + 3 Light)
- 1个地面站
- 总计: 9个节点

### 链路配置
- 同轨道相邻卫星: 星间链路 (低延迟)
- 跨轨道 Detect-Detect: 骨干链路
- Detect-Ground: 星地链路 (较高延迟)
