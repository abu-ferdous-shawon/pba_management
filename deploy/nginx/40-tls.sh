#!/bin/sh
# Use the real Let's Encrypt certificate when present; otherwise a self-signed one so a clean
# `docker compose up` always starts (browsers will warn until a real certificate is issued).
set -eu
mkdir -p /tmp/tls
LE=/etc/letsencrypt/live/club
if [ -f "$LE/fullchain.pem" ] && [ -f "$LE/privkey.pem" ]; then
  cp "$LE/fullchain.pem" /tmp/tls/fullchain.pem
  cp "$LE/privkey.pem" /tmp/tls/privkey.pem
  echo "tls: using Let's Encrypt certificate"
else
  openssl req -x509 -nodes -newkey rsa:2048 -days 365 -subj "/CN=localhost" \
    -keyout /tmp/tls/privkey.pem -out /tmp/tls/fullchain.pem >/dev/null 2>&1
  echo "tls: generated SELF-SIGNED certificate (replace with Let's Encrypt, see RUNBOOK)"
fi
