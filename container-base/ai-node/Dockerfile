FROM python:3.10-slim

ENV TZ=Asia/Shanghai
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

USER root

# 安装基础工具
RUN apt-get update && apt-get install -y \
    iproute2 \
    iputils-ping \
    curl \
    vim \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
    torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
    transformers \
    accelerate \
    flask

# 创建工作目录
WORKDIR /app

# 复制启动脚本
COPY scripts/entrypoint.sh /app/entrypoint.sh
COPY scripts/model_server.py /app/model_server.py
RUN chmod +x /app/entrypoint.sh

EXPOSE 5000

CMD ["bash", "/app/entrypoint.sh"]
