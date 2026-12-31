#!/bin/bash
# Renew the site's Let's Encrypt certificate and keep it renewing.
#
# Run on the server:  sudo bash renew-cert.sh
# Safe to run again. A certificate that is not close to expiry is left alone.
#
# The frontend container holds port 80, which certbot needs to prove control of
# the domain, so the site stops for about a minute while this runs.
set -euo pipefail

DOMAIN="${1:-movies.adityamore.dev}"
CERT="/etc/letsencrypt/live/$DOMAIN/fullchain.pem"

[ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }
command -v docker >/dev/null || { echo "docker not found."; exit 1; }

frontend() { docker ps -aq --filter label=com.docker.compose.service=frontend; }
expiry() { openssl x509 -in "$CERT" -noout -enddate 2>/dev/null || echo "no certificate found"; }

[ -n "$(frontend)" ] || { echo "No frontend container found."; exit 1; }

find_certbot() {
    local c
    for c in "$(command -v certbot || true)" /usr/local/bin/certbot /snap/bin/certbot /opt/certbot/bin/certbot; do
        if [ -n "$c" ] && [ -x "$c" ]; then echo "$c"; return 0; fi
    done
    return 1
}

CERTBOT="$(find_certbot || true)"
if [ -z "$CERTBOT" ]; then
    echo "Installing certbot..."
    dnf install -y certbot || apt-get install -y certbot || {
        python3 -m venv /opt/certbot && /opt/certbot/bin/pip install certbot
    }
    CERTBOT="$(find_certbot)"
fi

# certbot runs these around every renewal, including automatic ones.
HOOKS=/etc/letsencrypt/renewal-hooks
mkdir -p "$HOOKS/pre" "$HOOKS/post"
cat > "$HOOKS/pre/stop-frontend.sh" <<'EOF'
#!/bin/sh
docker ps -q --filter label=com.docker.compose.service=frontend | xargs -r docker stop
EOF
cat > "$HOOKS/post/start-frontend.sh" <<'EOF'
#!/bin/sh
docker ps -aq --filter label=com.docker.compose.service=frontend | xargs -r docker start
EOF
chmod +x "$HOOKS/pre/stop-frontend.sh" "$HOOKS/post/start-frontend.sh"

echo "Before: $(expiry)"

# Bring the site back however this script ends.
trap 'frontend | xargs -r docker start >/dev/null' EXIT
frontend | xargs -r docker stop >/dev/null

"$CERTBOT" certonly --standalone --non-interactive --agree-tos \
    --register-unsafely-without-email --keep-until-expiring \
    --cert-name "$DOMAIN" -d "$DOMAIN"

# A restart makes nginx read the new files.
frontend | xargs -r docker restart >/dev/null
echo "After:  $(expiry)"

openssl x509 -in "$CERT" -noout -checkend 2592000 >/dev/null || {
    echo "The certificate nginx uses still expires within 30 days:"
    "$CERTBOT" certificates
    exit 1
}

cat > /etc/systemd/system/cert-renew.service <<EOF
[Unit]
Description=Renew the HTTPS certificate

[Service]
Type=oneshot
ExecStart=$CERTBOT renew --quiet
EOF
cat > /etc/systemd/system/cert-renew.timer <<'EOF'
[Unit]
Description=Check for certificate renewal twice a day

[Timer]
OnCalendar=*-*-* 03,15:17:00
RandomizedDelaySec=30m
Persistent=true

[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now cert-renew.timer

echo "Testing automatic renewal (the site pauses once more)..."
"$CERTBOT" renew --dry-run

sleep 5
curl -sS -o /dev/null --resolve "$DOMAIN:443:127.0.0.1" \
    -w "HTTPS check: status %{http_code}, certificate verify result %{ssl_verify_result} (0 is good)\n" \
    "https://$DOMAIN/"
systemctl list-timers cert-renew.timer --no-pager
