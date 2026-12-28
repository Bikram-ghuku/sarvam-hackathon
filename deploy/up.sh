#!/usr/bin/env bash
# First start on a fresh server: gets a Let's Encrypt certificate, then runs Setu.
#   DOMAIN=1-2-3-4.sslip.io [EMAIL=you@example.com] deploy/up.sh   (EMAIL: certificate expiry notices)
# Images come from GitHub's registry; BUILD=1 builds them on this machine instead (needs ~3 GB RAM).
# Later updates: git pull, then run this again.
set -euo pipefail
cd "$(dirname "$0")"
: "${DOMAIN:?set DOMAIN}"
reg=(--register-unsafely-without-email); [[ -n "${EMAIL:-}" ]] && reg=(--email "$EMAIL" --no-eff-email)
export DOMAIN
grep -q '^SARVAM_API_KEY=.\+' ../.env 2>/dev/null || { echo "Put SARVAM_API_KEY=... in .env first"; exit 1; }
dc() { docker compose -f compose.yml "$@"; }
if [[ "${BUILD:-0}" == 1 ]]; then dc build; else dc pull api web; fi
live=/etc/letsencrypt/live/$DOMAIN
if ! dc run --rm --entrypoint test certbot -f "$live/fullchain.pem"; then
  # nginx won't start without a certificate: give it a throwaway one, then ask Let's Encrypt
  dc run --rm --entrypoint sh certbot -c "mkdir -p $live && openssl req -x509 -nodes -newkey rsa:2048 -days 1 \
    -keyout $live/privkey.pem -out $live/fullchain.pem -subj /CN=localhost"
  dc up -d nginx
  dc run --rm --entrypoint sh certbot -c "rm -rf $live /etc/letsencrypt/archive/$DOMAIN /etc/letsencrypt/renewal/$DOMAIN.conf"
  dc run --rm --entrypoint certbot certbot certonly --webroot -w /var/www/certbot -d "$DOMAIN" \
    "${reg[@]}" --agree-tos --non-interactive
  dc exec nginx nginx -s reload
fi
dc up -d
# nginx renders its template only at start, so restart it when the template changed
sum=$(sha256sum nginx.conf.template | cut -d' ' -f1)
if [[ "$(cat .nginx.sum 2>/dev/null)" != "$sum" ]]; then dc restart nginx && echo "$sum" > .nginx.sum; fi
echo "Setu is live at https://$DOMAIN"
