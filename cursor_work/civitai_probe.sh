#!/bin/bash
# civitai 解封探活：每 240s 测 meta 端点，恢复即写 RECOVERED 并退出；上限 30 轮（2h）
P=http://127.0.0.1:17891
for i in $(seq 1 30); do
  c=$(curl -s -x $P -o /dev/null -w '%{http_code}' --connect-timeout 10 "https://civitai.com/api/v1/models/2800589" 2>/dev/null)
  echo "$(date +%H:%M:%S) round$i: $c"
  if [ "$c" = "200" ]; then
    echo "RECOVERED at $(date +%H:%M:%S)"
    exit 0
  fi
  sleep 240
done
echo "GIVEUP after 30 rounds"
