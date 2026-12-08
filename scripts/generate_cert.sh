#!/usr/bin/env bash
# Creates the self-signed SSL/TLS certificate the app uses for HTTPS (SDS 2.4).
# Usage: bash scripts/generate_cert.sh [--force]
set -euo pipefail

cd "$(dirname "$0")/.."
CERT=certs/cert.pem
KEY=certs/key.pem

if [[ -f $CERT && -f $KEY && ${1:-} != --force ]]; then
    echo "The certificate already exists ($CERT). Use --force to replace it."
    exit 0
fi

mkdir -p certs
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
    -keyout "$KEY" -out "$CERT" \
    -subj "/CN=localhost" \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" 2>/dev/null
chmod 600 "$KEY"

echo "Created $CERT and $KEY (valid for 365 days)."
openssl x509 -in "$CERT" -noout -subject -enddate -ext subjectAltName
