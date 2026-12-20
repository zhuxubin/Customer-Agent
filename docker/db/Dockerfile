# 基于官方 postgres:16 编译安装 pgvector 扩展（避免依赖额外镜像源）
FROM postgres:16

RUN apt-get update \
    && apt-get install -y --no-install-recommends git build-essential postgresql-server-dev-16 ca-certificates \
    && git clone --branch v0.8.0 --depth 1 https://github.com/pgvector/pgvector.git /tmp/pgvector \
    && cd /tmp/pgvector && make && make install \
    && apt-get purge -y git build-essential postgresql-server-dev-16 \
    && rm -rf /var/lib/apt/lists/* /tmp/pgvector
