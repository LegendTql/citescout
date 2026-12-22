#!/bin/bash
# Keeps the CiteScout embedding / reranking server running on GPU 1 of the GPU machine.
#
# If the server is stopped from outside (another user's driver experiment kills it by
# name), it is started again after RESTART_DELAY seconds. It gives up when another
# user's process is using GPU 1, or when the server cannot start 10 times in a row.
# Stop it yourself with:  touch $B/emb_server.stop; pkill -u "$USER" -f "uvicorn emb_server"
B=${B:-/mnt/data/ann/lyc}
. "$B/env.sh"
export CUDA_VISIBLE_DEVICES=1
LIFE=$B/logs/emb_server_life.log
STOP=$B/emb_server.stop
RESTART_DELAY=${RESTART_DELAY:-90}   # leaves room for a driver reload before we return
cd "$B" || exit 1
rm -f "$STOP"

gpu1_busy() {  # a compute process on GPU 1 that is not ours
  local uuid pid owner
  uuid=$(nvidia-smi --query-gpu=index,uuid --format=csv,noheader 2>/dev/null | awk -F', ' '$1==1{print $2}')
  [ -z "$uuid" ] && return 1
  for pid in $(nvidia-smi --query-compute-apps=gpu_uuid,pid --format=csv,noheader 2>/dev/null | awk -F', ' -v u="$uuid" '$1==u{print $2}'); do
    owner=$(ps -o user= -p "$pid" 2>/dev/null | tr -d ' ')
    if [ -n "$owner" ] && [ "$owner" != "$(id -un)" ]; then
      echo "== $(date +%F_%T) GPU 1 is in use by $owner (pid $pid)" >> "$LIFE"
      return 0
    fi
  done
  return 1
}

# idle for a whole minute, not just this instant: someone running job after job on
# GPU 1 leaves gaps of a few seconds between them
gpu1_idle_for_a_minute() {
  local n
  for n in 1 2 3 4 5 6; do
    gpu1_busy && return 1
    sleep 10
  done
  return 0
}

fast_fails=0
while true; do
  if ! gpu1_idle_for_a_minute; then
    echo "== $(date +%F_%T) giving up: GPU 1 is in use by someone else" >> "$LIFE"
    exit 1
  fi
  echo "== $(date +%F_%T) starting" >> "$LIFE"
  began=$(date +%s)
  venv-emb/bin/uvicorn emb_server:app --host 127.0.0.1 --port 8090 > "$B/logs/emb_server_gpu1.log" 2>&1 < /dev/null
  code=$?
  echo "== $(date +%F_%T) exited code $code after $(( $(date +%s) - began )) s" >> "$LIFE"
  if [ -e "$STOP" ]; then
    echo "== $(date +%F_%T) stop requested" >> "$LIFE"
    rm -f "$STOP"
    exit 0
  fi
  if [ $(( $(date +%s) - began )) -lt 30 ]; then
    fast_fails=$((fast_fails + 1))
    if [ "$fast_fails" -ge 10 ]; then
      echo "== $(date +%F_%T) giving up: the server cannot start" >> "$LIFE"
      exit 1
    fi
  else
    fast_fails=0
  fi
  sleep "$RESTART_DELAY"
done
