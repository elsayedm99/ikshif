#!/usr/bin/env bash
# Start the Ikshif web app for staff on the clinic network (port 8000).
set -euo pipefail
cd "$(dirname "$0")/.."
ADDR=$(hostname -I 2>/dev/null | awk '{print $1}')
echo "Staff open:  http://${ADDR:-<this-box-ip>}:8000  on the clinic Wi-Fi"
exec ikshif serve "$@"
