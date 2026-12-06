#!/usr/bin/env bash
# Stops only the processes on this folder's ports (8206 and 5206).
for p in 8206 5206; do pids=$(lsof -ti :$p 2>/dev/null || true); [ -n "$pids" ] && kill $pids; done
exit 0
