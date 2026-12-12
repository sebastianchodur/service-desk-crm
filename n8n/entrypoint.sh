#!/bin/sh
# Import the CRM workflow and the Mailpit SMTP connection, publish the workflow, start n8n.
# Runs on every start, so the files in this folder are always what n8n uses.
set -e

# n8n 3 creates its encryption keys on its first start, and the import commands need
# them. On a fresh volume: start n8n once, wait until it answers, stop it.
MARK=/home/node/.n8n/.crm-first-start-done
if [ ! -f "$MARK" ]; then
  n8n start >/tmp/n8n-first-start.log 2>&1 &
  pid=$!
  i=0
  until wget -qO- http://127.0.0.1:5678/healthz >/dev/null 2>&1; do
    i=$((i + 1))
    if [ "$i" -gt 120 ]; then
      echo "n8n did not start, see /tmp/n8n-first-start.log" >&2
      break
    fi
    sleep 1
  done
  kill "$pid"
  wait "$pid" || true
  touch "$MARK"
fi

n8n import:credentials --input=/import/mailpit-smtp.json
n8n import:workflow --input=/import/crm-events.json
n8n publish:workflow --id=crmEventsFlow01
exec n8n start
