# 基于官方 postgres:16 编译安装 pgvector 扩展（使用国内镜像源加速）
FROM postgres:16

# Debian apt 源换成阿里云镜像（兼容 debian.sources 与旧 sources.list）
RUN if [ -f /etc/apt/sources.list.d/debian.sources ]; then \
      sed -i 's|deb.debian.org|mirrors.aliyun.com|g; s|security.debian.org|mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources; \
    fi \
    && if [ -f /etc/apt/sources.list ]; then \
      sed -i 's|deb.debian.org|mirrors.aliyun.com|g; s|security.debian.org|mirrors.aliyun.com|g' /etc/apt/sources.list; \
    fi

RUN apt-get update \
    && apt-get install -y --no-install-recommends git build-essential postgresql-server-dev-16 ca-certificates \
    && (git clone --branch v0.8.0 --depth 1 https://gitcode.com/gh_mirrors/pg/pgvector.git /tmp/pgvector \
        || git clone --branch v0.8.0 --depth 1 https://github.com/pgvector/pgvector.git /tmp/pgvector) \
    && cd /tmp/pgvector && make && make install \
    && apt-get purge -y git build-essential postgresql-server-dev-16 \
    && rm -rf /var/lib/apt/lists/* /tmp/pgvector
