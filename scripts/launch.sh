#!/bin/sh
# Guides the owner through everything that has to happen before the first pilot customer.
#   scripts/launch.sh            what is done and what is next
#   scripts/launch.sh keys       one step; run it again as often as you like
# It never pushes, publishes, buys, deletes or deploys: it shows the command and checks the result afterwards.
# Keys are typed without being shown, go only into .env, and are never printed. Progress is kept in .launch.
set -eu
cd "$(dirname "$0")/.."
REPO="${LAUNCH_REPO:-Sarishc/Stratify-AI}" BRANCH=release/1.0.0-rc.3 LEAK=e5636259
bad=0
touch .launch

say() { printf '%s\n' "$*"; }
title() { printf '\n== %s\n   Cost: %s\n\n' "$1" "$2"; }
show() { printf '\n    %s\n\n' "$1"; }
ok() { say "  ok     $1"; }
no() { say "  WRONG  $1"; bad=1; }
have() { command -v "$1" >/dev/null 2>&1; }
yes() { printf '%s [y/n] ' "$1"; read -r a || a=n; case "$a" in y|Y|yes) return 0 ;; *) return 1 ;; esac; }
ask() { printf '%s: ' "$1" >&2; read -r a || a=; printf '%s' "$a"; }
hidden() { # reads without showing it
  printf '%s (not shown): ' "$1" >&2
  if [ -t 0 ]; then stty -echo; trap 'stty echo' INT EXIT; fi
  read -r a || a=
  if [ -t 0 ]; then stty echo; trap - INT EXIT; printf '\n' >&2; fi
  printf '%s' "$a"
}
get() { [ -f .env ] && sed -n "s/^$1=//p" .env | tail -1 || true; }
put() { # the value travels in the environment, not in the arguments that other programs can see
  umask 077; [ -f .env ] || scripts/setup.sh >/dev/null
  NAME="$1" VALUE="$2" awk 'BEGIN{n=ENVIRON["NAME"]"="} index($0,n)==1{if(!d)print n ENVIRON["VALUE"]; d=1; next} {print} END{if(!d)print n ENVIRON["VALUE"]}' .env > .env.new
  mv .env.new .env
}
# checked: a command saw it. said: only your word for it.
note() { sed "/^$1|/d" .launch > .launch.new; printf '%s|%s|%s|%s\n' "$1" "$2" "$(date +%F)" "$3" >> .launch.new; mv .launch.new .launch; say "Noted: $3 ($2)."; }
state() { sed -n "s/^$1|\([a-z]*\)|\([0-9-]*\)|\(.*\)/\1 \2: \3/p" .launch; }
open_() { sed "/^$1|/d" .launch > .launch.new; mv .launch.new .launch; say; say "Still open: $2"; }
on_server() { case "$(get ENVIRONMENT)" in staging|production) return 0 ;; esac; return 1; }
server_only() { on_server && return 0; say "Run this part on the server, in the project folder:"; show "scripts/launch.sh $1"; return 1; }

keys() {
  title "Old keys that were published" "nothing"
  say "Three values were in the public history. Each file is compared with them; no value is printed."
  found=0
  compare() {
    [ -r "$1" ] || { say "  $1: cannot be read"; found=1; return; }
    for n in ENCRYPTION_KEY JWT_SECRET_KEY POSTGRES_PASSWORD; do
      v="$(git show "$LEAK:frontend/.env" | sed -n "s/^$n=//p" | tail -1 | tr -d "\"' \r")"
      [ -n "$v" ] || { say "  $n: could not be read from the history"; found=1; continue; }
      # whole values only: the database password is a common word
      if sed -e 's/^[^=]*=//' "$1" | tr -d "\"' \r" | V="$v" awk '$0==ENVIRON["V"]||index($0,":"ENVIRON["V"]"@"){f=1} END{exit !f}'; then
        say "  $1: USES the published $n. Replace it."; found=1; fi
    done
  }
  if [ -f .env ]; then compare .env; fi
  say "Give the path of any other settings file of this project (an old copy, a file from a server). Empty line to go on."
  while p="$(ask "File")"; [ -n "$p" ]; do compare "$p"; done
  [ $found = 0 ] && say "No compared file uses a published value."
  if have gh && gh auth status >/dev/null 2>&1; then
    say "Stored at GitHub for this repository (names only; empty is good):"
    { gh secret list -R "$REPO"; gh variable list -R "$REPO"; } 2>/dev/null | cut -f1 | sed 's/^/  /'
  fi
  say; say "Now look in every hosting account you ever used for this project (Vercel, Render, Railway, Heroku, AWS, Supabase),"
  say "under environment variables, for ENCRYPTION_KEY, JWT_SECRET_KEY and POSTGRES_PASSWORD. Links and steps:"
  say "docs/market-readiness/CREDENTIAL_REMEDIATION.md, step 1"
  if [ $found = 0 ] && yes "Have you looked, and is none of the three in use anywhere?"; then note keys said "published keys are not in use"
  else open_ keys "replace them: docs/market-readiness/CREDENTIAL_REMEDIATION.md, What to do. The simplest repair is to switch the old version off."; fi
}

repo() {
  title "Repository on GitHub" "nothing. Checks are free for a public repository"
  have gh || { say "Install GitHub's command from https://cli.github.com and run: gh auth login"; return; }
  see="$(gh repo view "$REPO" --json visibility --jq .visibility)"; head="$(git rev-parse "$BRANCH")"
  far="$(gh api "repos/$REPO/commits/$BRANCH" --jq .sha 2>/dev/null)" || far=""
  hook="$(git config core.hooksPath || true)"
  [ "$hook" = .githooks ] || { say "Check every commit on this computer for keys:"; show "make hooks"; }
  say "1. Visibility: $see. You decided on 28 December 2026 to keep it public, so everybody can read the code and its rules."
  say "   For the opposite view see docs/market-readiness/LICENSING.md."
  if [ "$far" != "$head" ]; then
    say "2. The branch is not on GitHub in its present state. Push it, then open a draft pull request:"
    say "   the checks run only for a pull request. Nothing is merged and main stays as it is."
    show "git push origin $BRANCH"
    show "gh pr create -R $REPO --draft --base main --head $BRANCH --title 'Release candidate 1.0.0-rc.3' --body-file docs/launch/RELEASE_CANDIDATE.md"
    open_ repo "steps above, then run this again."; return
  fi
  say "2. Pushed: yes. Checks for this version:"
  gh pr checks "$BRANCH" -R "$REPO" 2>&1 | cut -f1,2 | sed 's/^/   /' || true
  # Required checks only: every job of this commit must have ended well.
  bad="$(gh api "repos/$REPO/commits/$head/check-runs" --jq '[.check_runs[]|select(.conclusion!="success" and .conclusion!="skipped")]|length')"
  all="$(gh api "repos/$REPO/commits/$head/check-runs" --jq '.total_count')"
  say "3. By hand: turn on two-factor sign-in at https://github.com/settings/security, and remove old tokens at https://github.com/settings/tokens"
  if [ "$bad" = 0 ] && [ "$all" -gt 0 ]; then note repo checked "$all checks passed for $(git rev-parse --short "$head")"
  else open_ repo "$bad of $all checks not passed."; fi
}

invoices() {
  title "Real invoices" "nothing but a day of work"
  say "Written permission first, then 40 digital invoices in English from at least 10 suppliers. They stay on this computer."
  show "make pilot DO=start"
  say "It explains each further step. Method and pass marks: docs/launch/PILOT_PLAN.md"
  r=backend/data/pilot/report.md
  if [ -f "$r" ]; then say "Last report:"; sed -n '/^Verdict/p' "$r"
    if grep -q '^Verdict: go on' "$r"; then note invoices checked "week 0 passed"; else open_ invoices "the report does not say go on."; fi
  else open_ invoices "no report yet."; fi
}

stripe_() {
  title "Stripe in test mode" "nothing. No real money can move; a live key is refused"
  say "1. At https://dashboard.stripe.com open a sandbox, then Developers, API keys, Create restricted key."
  say "   Write access: Products, Prices, Customers, Subscriptions, Checkout Sessions, Customer portal, Invoices,"
  say "   PaymentMethods, Test clocks. Read access: Events."
  k="$(get STRIPE_SECRET_KEY)"
  if [ -z "$k" ]; then k="$(hidden "2. Paste the key that starts with rk_test_")"
    case "$k" in
      rk_test_*|sk_test_*) put STRIPE_SECRET_KEY "$k"; say "Saved in .env." ;;
      *_live_*) say "That is a LIVE key. It was not saved."; return ;;
      *) say "That is not a test key. Nothing was saved."; return ;;
    esac
  fi
  case "$k" in *_test_*) ;; *) say "STRIPE_SECRET_KEY in .env is not a test key. Remove it first."; return ;; esac
  if yes "3. Let Stripe run a whole subscription now (about 5 minutes, in throwaway containers)?"; then
    if STRIPE_SANDBOX_KEY="$k" scripts/test-in-docker.sh tests/live/test_stripe_sandbox.py -v; then note stripe checked "subscription test passed inside Stripe; card page still to try"
    else open_ stripe "the test failed. Keep the text above; it says which step."; return; fi
  fi
  if yes "4. Make the plans in Stripe and save their numbers in .env?"; then
    docker compose --profile dev up -d --wait >/dev/null 2>&1 || { say "Start the product first: make up"; return; }
    lines="$(docker compose exec -T api python -m app.admin stripe-setup)" || { say "Stripe refused. A permission is probably missing."; return; }
    for l in $lines; do case "$l" in STRIPE_[A-Z_]*=*) put "${l%%=*}" "${l#*=}" ;; esac; done
    say "Saved."
  fi
  say "5. In a second window, and leave it running. Paste the whsec_ value it prints here:"
  show "stripe listen --events customer.subscription.created,customer.subscription.updated,customer.subscription.deleted --forward-to localhost:${WEB_PORT:-3000}/api/v1/billing/webhook"
  w="$(hidden "whsec_, or empty to keep what is there")"
  case "$w" in whsec_*) put STRIPE_WEBHOOK_SECRET "$w"; say "Saved. Run: make up" ;; "") ;; *) say "Not a webhook secret; not saved." ;; esac
  say "6. Work through the table in docs/launch/STRIPE_SETUP.md with card 4242 4242 4242 4242."
  if state stripe | grep -q '^checked' && yes "Did every row do what the table says?"; then note stripe checked "subscription test passed inside Stripe; card page tried by the owner"; fi
}

server() {
  title "Domain and staging server" "\$24 a month for the server, billed by the second, and about \$1 to \$2 a month for the domain (assumed)"
  if on_server; then
    say "This is the server ($(get ENVIRONMENT)). Checking from here:"; docker compose exec -T api python -m app.check_services domain || true
    say "Now run the same step on your own computer: it also looks from outside."; return
  fi
  d="$(ask "The address, for example test.example.com (empty: show me what to buy first)")"
  if [ -z "$d" ]; then
    say "1. A domain, at any registrar."
    say "2. DigitalOcean: set a billing alert, then Create, Droplet: Ubuntu LTS, Basic, 2 CPU and 4 GB, SSH key, no password."
    say "3. Networking, Firewalls: incoming 80 and 443 from everywhere, 22 from your own address only."
    say "4. DNS: an A record 'test' with the server's IP address."
    say "5. On the server, after 'ssh root@<address>':"
    show "curl -fsSL https://get.docker.com | sh"
    say "   Then give it the code (a private repository needs a read-only deploy key: GitHub, Settings, Deploy keys),"
    say "   and in the project folder:"
    show "scripts/setup.sh staging test.example.com"
    show "scripts/launch.sh email"
    show "docker compose up -d --build --wait"
    open_ server "nothing bought yet."; return
  fi
  case "$d" in *[!A-Za-z0-9.-]*|"") say "Only the name, without https:// or a slash."; return ;; esac
  bad=0
  ip="$(dig +short "$d" A | grep -E '^[0-9.]+$' | head -1)"
  if [ -n "$ip" ]; then ok "$d leads to $ip"; else no "no A record yet; a new one can take an hour"; fi
  c="$(curl -s -m 15 -o /dev/null -w '%{http_code}' "https://$d/api/v1/status" || true)"
  if [ "$c" = 200 ]; then ok "https works; database, queue and reader answer"; else no "https://$d/api/v1/status answers $c instead of 200"; fi
  c="$(curl -s -m 15 -o /dev/null -w '%{http_code} %{redirect_url}' "http://$d/" || true)"
  case "$c" in 30*" https://"*) ok "http is sent on to https" ;; *) no "http is not sent on to https" ;; esac
  if curl -s -m 15 -o /dev/null -D - "https://$d/" | grep -qi '^strict-transport-security'; then ok "browsers are told to stay on https"; else no "strict-transport-security is missing"; fi
  for p in 5432 6379 8000; do
    # a connection time above zero means that somebody answered
    case "$(curl -s --connect-timeout 3 -m 4 -o /dev/null -w '%{time_connect}' "http://$d:$p/" || true)" in
      0.000000|0) ok "port $p is closed" ;; *) no "port $p is open to the internet: close it in the firewall" ;; esac; done
  if [ $bad = 0 ]; then note server checked "$d answers over https"; else open_ server "the lines marked WRONG."; fi
}

email() {
  title "Email" "nothing up to 3,000 a month and 100 a day at Resend, then \$20 a month"
  d="$(ask "The domain you send from, for example example.com")"
  case "$d" in *[!A-Za-z0-9.-]*|"") say "Only the domain."; return ;; esac
  bad=0
  if dig +short TXT "resend._domainkey.$d" | grep -q 'p='; then ok DKIM; else no "DKIM: copy the records from Resend, Domains"; fi
  if { dig +short TXT "send.$d"; dig +short TXT "$d"; } | grep -q 'v=spf1'; then ok SPF; else no "SPF: copy the records from Resend, Domains"; fi
  if dig +short TXT "_dmarc.$d" | grep -q 'v=DMARC1'; then ok DMARC; else no "DMARC: add a TXT record named _dmarc: v=DMARC1; p=none; rua=mailto:you@$d"; fi
  server_only email || { [ $bad = 0 ] || open_ email "the records marked WRONG."; return 0; }
  if [ -z "$(get SMTP_PASSWORD)" ]; then
    k="$(hidden "Resend API key, sending access for this domain only")"; [ -n "$k" ] || { say "Nothing was saved."; return; }
    put SMTP_HOST smtp.resend.com; put SMTP_PORT 2587; put SMTP_STARTTLS true; put SMTP_USER resend; put SMTP_PASSWORD "$k"
    put EMAIL_FROM "Stratify AI <no-reply@$d>"
    put CONTACT_EMAIL "$(ask "Who gets questions from customers")"; put ALERT_EMAIL "$(ask "Who gets alarms")"
    say "Saved. Start or restart the product, then run this step again:"; show "docker compose up -d --build --wait"; open_ email "not tried yet."; return
  fi
  to="$(ask "Send a test to (use a Gmail or Outlook address)")"
  if docker compose exec -T api python -m app.check_services email "$to" && [ $bad = 0 ] && yes "Did it arrive in the inbox, and does 'Show original' say PASS for SPF, DKIM and DMARC?"; then
    note email checked "accepted by the provider; owner saw it arrive with three passes"
  else open_ email "see above; help is in docs/launch/SERVICES.md."; fi
}

monitor() {
  title "Outside monitor" "nothing on the free plan of most services (assumed)"
  say "1. Open an account at an uptime service. Add an HTTPS check: https://<your address>/api/v1/status, every minute,"
  say "   alarm after 2 minutes, to an email or phone that does not depend on this server."
  server_only monitor || return 0
  say "2. Prove that it calls you. Stop the reader; the address reports a problem after about 3 minutes:"
  show "docker compose stop worker"
  say "3. When the alarm has come, start it again, and wait for the all-clear:"
  show "docker compose start worker"
  if yes "Did both messages arrive?"; then note monitor said "alarm and all-clear received"; else open_ monitor "no proven alarm yet."; fi
}

backup() {
  title "Backups at another company" "nothing for the first 10 GB at Backblaze B2, then \$6.95 a TB a month"
  server_only backup || return 0
  have rclone || { say "Install the copier, then make a remote named b2 (private bucket, key for that bucket only):"; show "apt install -y rclone && rclone config"; open_ backup "rclone is missing."; return; }
  r="$(get BACKUP_REMOTE)"
  if [ -z "$r" ]; then r="$(ask "Where to, for example b2:stratify-backups")"; [ -n "$r" ] || return 0; put BACKUP_REMOTE "$r"; fi
  say "Both of these must be in your password manager. Read them there, not here: ENCRYPTION_KEY, BACKUP_PASSPHRASE."
  yes "Are both there?" || { open_ backup "without them no backup can be read. Copy them from .env on the server."; return; }
  f="$(scripts/backup.sh)" || { open_ backup "the backup failed; the reason is above."; return; }
  f="$(printf '%s\n' "$f" | tail -1)"
  rclone lsf "$r" | grep -qx "$(basename "$f")" || { open_ backup "the copy did not reach $r."; return; }
  say "Backup made and copied. Now restoring it into an empty installation beside this one."
  scripts/test-restore.sh "$f" || { open_ backup "the restore failed."; return; }
  if crontab -l 2>/dev/null | grep -q scripts/backup.sh; then note backup checked "copied to $r, restored, and scheduled nightly"
  else say "Last: every night at 2:30. Open 'crontab -e' and add:"; show "30 2 * * * cd $(pwd) && scripts/backup.sh >> backups/log 2>&1"; open_ backup "not scheduled yet; run this again afterwards."; fi
}

legal() {
  title "Lawyer" "ask for a fixed price"
  say "Give them: /terms and /privacy, the list of companies that receive data (docs/launch/SERVICES.md), the limits in"
  say "docs/launch/RELEASE_CANDIDATE.md, and week 0 to 4 of docs/launch/PILOT_PLAN.md. Ask for: both texts, an agreement on"
  say "processing data, liability for wrong values, and the pilot agreement."
  if yes "Are all four approved in writing?"; then note legal said "approved in writing"; else open_ legal "not approved yet."; fi
}

status() {
  say "Before the first pilot customer. 'checked' was seen by a command, 'said' is your word."; say
  next=""
  line() { s="$(state "$1")"; [ -n "$s" ] || { s=open; [ -n "$next" ] || next="$1"; }; printf '  %-9s %-26s %-22s %s\n' "$1" "$2" "$3" "$s"; }
  line keys "Old published keys" "free"
  line repo "Pushed and checked" "free"
  line invoices "40 real invoices, timed" "free"
  line stripe "Payments in test mode" "free"
  line server "Domain and server" "about \$26 a month"
  line email "Email that arrives" "free to start"
  line monitor "Outside monitor" "free (assumed)"
  line backup "Backups elsewhere" "free to start"
  line legal "Lawyer" "a fee"
  say; say "Email, monitor and backup are finished on the server, which keeps its own list."
  say "The pilot itself: about \$65 to \$85 a month, with the larger server and its machine backups."
  if [ -n "$next" ]; then say "Next:"; show "scripts/launch.sh $next"
  else say "Everything is noted. Compare with docs/market-readiness/READINESS_ASSESSMENT.md before inviting a customer."; fi
}

case "${1:-status}" in
  keys|repo|invoices|server|email|monitor|backup|legal|status) "${1:-status}" ;;
  stripe) stripe_ ;;
  *) say "Steps: keys repo invoices stripe server email monitor backup legal"; exit 1 ;;
esac
