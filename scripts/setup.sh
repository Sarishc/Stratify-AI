#!/bin/sh
# Creates .env with random secrets. Leaves an existing .env alone.
#   scripts/setup.sh                              this computer
#   scripts/setup.sh staging test.example.com     a server; also: production app.example.com
set -eu
cd "$(dirname "$0")/.."
[ -f .env ] && { echo ".env already exists; leaving it as it is."; exit 0; }
umask 077
hex() { openssl rand -hex 24; }
fernet() { openssl rand -base64 32 | tr '+/' '-_'; }
sed -e "s|^DB_PASSWORD=$|DB_PASSWORD=$(hex)|" -e "s|^APP_DB_PASSWORD=$|APP_DB_PASSWORD=$(hex)|" \
    -e "s|^REDIS_PASSWORD=$|REDIS_PASSWORD=$(hex)|" -e "s|^ENCRYPTION_KEY=$|ENCRYPTION_KEY=$(fernet)|" \
    -e "s|^BACKUP_PASSPHRASE=$|BACKUP_PASSPHRASE=$(hex)|" -e "s|^METRICS_TOKEN=$|METRICS_TOKEN=$(hex)|" \
    .env.example > .env
if [ $# -gt 0 ]; then
  case "$1" in staging|production) ;; *) echo "Say staging or production." >&2; exit 1 ;; esac
  : "${2:?give the domain, for example app.example.com}"
  sed -e "s|^ENVIRONMENT=.*|ENVIRONMENT=$1|" -e "s|^APP_URL=.*|APP_URL=https://$2|" -e "s|^SMTP_STARTTLS=.*|SMTP_STARTTLS=true|" \
      -e "s|^SMTP_HOST=.*|SMTP_HOST=|" -e "s|^SMTP_PORT=.*|SMTP_PORT=2587|" .env > .env.new
  printf '\n# Set by scripts/setup.sh %s\nSITE_ADDRESS=%s\nCOMPOSE_FILE=compose.yaml:deploy/compose.prod.yaml\nVERSION=first\n' "$1" "$2" >> .env.new
  mv .env.new .env
  echo "Now set SMTP_HOST, SMTP_USER, SMTP_PASSWORD, EMAIL_FROM, CONTACT_EMAIL and ALERT_EMAIL in .env. It does not start without them."
  echo "SMTP_PORT is 2587, because DigitalOcean blocks 25, 465 and 587. Change it if your email provider has no such port."
fi
echo "Created .env with new secrets. Copy ENCRYPTION_KEY and BACKUP_PASSPHRASE to a password manager."
