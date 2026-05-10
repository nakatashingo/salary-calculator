#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# 認証情報を .env から読み込む
set -a
source "$SCRIPT_DIR/.env"
set +a

python3 "$SCRIPT_DIR/salary.py" >> "$SCRIPT_DIR/salary.log" 2>&1
