#!/usr/bin/env bash
set -euo pipefail

DOMAIN="${1:-}"
REPO="https://github.com/$(git remote get-url origin 2>/dev/null | sed 's|.*github.com[:/]||;s|\.git$||').git"
APP_DIR="/opt/revin"

echo "=== revin deploy script ==="

# --- 1. System packages ---
echo "[1/6] Installing system packages..."
apt-get update -qq
apt-get install -y -qq docker.io docker-compose-plugin nginx certbot python3-certbot-nginx git ufw >/dev/null

# --- 2. Docker ---
echo "[2/6] Enabling Docker..."
systemctl enable --now docker

# --- 3. Clone / pull repo ---
echo "[3/6] Cloning repo..."
if [ -d "$APP_DIR/.git" ]; then
  cd "$APP_DIR" && git pull
else
  rm -rf "$APP_DIR"
  git clone "$REPO" "$APP_DIR"
fi
cd "$APP_DIR"

# --- 4. Create .env if missing ---
if [ ! -f .env ]; then
  echo "[4/6] Creating .env from template..."
  cp .env.example .env
  echo "  >>> Edit $APP_DIR/.env with your LinkedIn credentials, then re-run this script."
  exit 0
else
  echo "[4/6] .env exists, skipping."
fi

# --- 5. Build & start ---
echo "[5/6] Building and starting containers..."
docker compose up -d --build

# --- 6. Nginx + SSL ---
if [ -z "$DOMAIN" ]; then
  read -rp "Enter your domain (e.g. api.example.com): " DOMAIN
fi

# Nginx reverse proxy
cat > /etc/nginx/sites-available/revin.conf <<NGINX
server {
    listen 80;
    server_name $DOMAIN;
    return 301 https://\$host\$request_uri;
}

server {
    listen 443 ssl;
    server_name $DOMAIN;

    ssl_certificate /etc/letsencrypt/live/$DOMAIN/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$DOMAIN/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
NGINX

ln -sf /etc/nginx/sites-available/revin.conf /etc/nginx/sites-enabled/revin.conf
rm -f /etc/nginx/sites-enabled/default

# Get SSL cert
certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --email "admin@$DOMAIN" || true

# Restart nginx
systemctl enable --now nginx
systemctl reload nginx

# --- 6. Firewall ---
ufw allow OpenSSH >/dev/null
ufw allow 'Nginx Full' >/dev/null
ufw --force enable >/dev/null

# --- Done ---
echo ""
echo "=== Deployment complete ==="
echo "  Domain:  https://$DOMAIN"
echo "  API:     https://$DOMAIN/profile/{vanity}"
echo "  Docs:    https://$DOMAIN/docs"
echo ""
echo "  Next steps:"
echo "  1. Point your Cloudflare DNS A-record ($DOMAIN) → $(curl -s ifconfig.me)"
echo "  2. In Cloudflare: SSL/TLS mode = Full (Strict)"
echo "  3. To login: docker compose -f $APP_DIR/docker-compose.yml exec revin python server.py login --headful"
