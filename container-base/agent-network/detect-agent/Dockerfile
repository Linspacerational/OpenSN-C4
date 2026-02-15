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
    net-tools \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖 - 包含AI模型支持
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
    torch --index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
    transformers \
    accelerate \
    flask \
    requests \
    psutil \
    loguru \
    numpy \
    scikit-learn

WORKDIR /app

COPY scripts/ /app/

RUN chmod +x /app/entrypoint.sh

# Detect Agent 端口
# 5000: AI模型推理
# 5003: 接收Light Agent状态报告
# 5004: 与Ground Agent通信
EXPOSE 5000 5003 5004

CMD ["bash", "/app/entrypoint.sh"]
