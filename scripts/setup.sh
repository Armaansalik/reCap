#!/usr/bin/env bash
# One-time Ubuntu setup for ReCap (run from the project root).
set -euo pipefail
sudo apt update
sudo apt install -y mininet openvswitch-switch iperf3 stress-ng sqlite3 git curl
sudo systemctl enable --now openvswitch-switch
command -v uv >/dev/null || { curl -LsSf https://astral.sh/uv/install.sh | sh; export PATH="$HOME/.local/bin:$PATH"; }
[ -d "$HOME/recap-env" ] || uv venv --python 3.8 "$HOME/recap-env"
source "$HOME/recap-env/bin/activate"
uv pip install "setuptools==57.5.0" wheel pbr
PBR_VERSION=4.34 uv pip install --no-build-isolation -r requirements.txt
ryu-manager --version
