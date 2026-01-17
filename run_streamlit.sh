#!/usr/bin/env bash
set -euo pipefail

# 启动 Streamlit 的 helper 脚本（在 ngs-analysis conda 环境中运行）
# 使用项目下的 .streamlit/config.toml 指定端口（8502）和地址（0.0.0.0）

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "Starting Streamlit (ngs-analysis) using config .streamlit/config.toml"
conda run -n ngs-analysis streamlit run ./streamlit_app.py --server.address 0.0.0.0 --server.headless true
tail -f /app_streamlit.log