FROM python:3.10-slim

ENV TZ=Asia/Shanghai
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

USER root

# 安装基础网络工具
RUN apt-get update && apt-get install -y \
    iproute2 \
    iputils-ping \
    curl \
    procps \
    net-tools \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
    flask \
    requests \
    psutil \
    loguru

WORKDIR /app

COPY scripts/ /app/

RUN chmod +x /app/entrypoint.sh

# Light Agent 端口
EXPOSE 5001 5002

CMD ["bash", "/app/entrypoint.sh"]
