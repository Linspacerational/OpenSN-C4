FROM python:3.10-slim

ENV TZ=Asia/Shanghai
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

USER root

# 安装基础工具
RUN apt-get update && apt-get install -y \
    iproute2 \
    iputils-ping \
    curl \
    procps \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖 - 包含AI模型支持
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
    torch --index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
    transformers \
    accelerate \
    flask \
    requests \
    loguru

WORKDIR /app

COPY scripts/ /app/

RUN chmod +x /app/entrypoint.sh

# Ground Agent 端口
# 5005: 故障决策API
# 5006: 监控面板
EXPOSE 5005 5006

CMD ["bash", "/app/entrypoint.sh"]
