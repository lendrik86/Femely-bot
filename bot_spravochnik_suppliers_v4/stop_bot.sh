#!/usr/bin/env bash
cd "$(dirname "$0")"
[ -f run.pid ] && kill "$(cat run.pid)" 2>/dev/null || true
echo "stopped"
