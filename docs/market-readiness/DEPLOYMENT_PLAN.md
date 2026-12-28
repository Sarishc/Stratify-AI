# Deployment

Nothing has been deployed and no cloud resource exists. The original README mentioned Terraform; there was none, and one machine does not need it.

## Environments

| | Development | Staging | Production |
|---|---|---|---|
| Start | `make up` | production files, own domain and secrets | production files |
| `ENVIRONMENT` | development | staging | production |
| Stripe | none or test | test | live, only after approval |
| Data | invented | invented | customers |

Staging and production refuse to start with an `http` address, missing keys, sign-in links written to logs, or rate limits off.

## First installation

Needs: a Linux machine (4 cores, 8 GB, encrypted disk; 2 cores and 4 GB with `WORKER_CONCURRENCY=1` for staging), Docker, a domain pointing at it, ports 80 and 443 open, an email provider.

```bash
git clone https://github.com/Sarishc/Stratify-AI.git && cd Stratify-AI
```
```bash
scripts/setup.sh staging test.example.com
```

For customers: `production app.example.com`. This writes `.env` with new secrets, the address, and the production files for every later command. Then set `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`, `CONTACT_EMAIL` and `ALERT_EMAIL`. It refuses to start without them. Steps for each service: [SERVICES.md](../launch/SERVICES.md). **DigitalOcean blocks ports 25, 465 and 587**, so `SMTP_PORT` is set to 2587, which Resend accepts.

```bash
docker compose up -d --build --wait
```

Caddy fetches and renews the certificate. **Copy `ENCRYPTION_KEY` and `BACKUP_PASSPHRASE` to a password manager now.** Without them neither files nor backups can be read.

### Payments and accounting

Follow [STRIPE_SETUP.md](../launch/STRIPE_SETUP.md) and [INTEGRATIONS.md](../launch/INTEGRATIONS.md). Use test credentials on staging. A live Stripe key is refused unless `STRIPE_ALLOW_LIVE=true`.

## Release

```bash
scripts/deploy.sh <tag or commit>
```

It backs up, builds beside the running version, starts the new one, waits until database, queue and reading worker answer, and only then remembers it. **If anything fails it puts the previous version back** and ends with an error.

Rehearsed on 28 December 2026 on this computer with a version made to crash after changing the database: 1 minute 50 seconds from start to the old version answering again, no data lost. A good version took 20 seconds with most of the build already done. Expect a few seconds of interruption; a failed one interrupts for up to two minutes.

The previous version must accept the new database layout, so changes only add. Remove a column one release after the code stops using it. If a change damaged data, restore the backup that the script made.

### Automatic releases from GitHub

`.github/workflows/deploy.yml` runs the same script over SSH: staging after the checks pass on `main`, production by hand. Without a server it does nothing. It has **never run on GitHub**. To turn it on, once a server exists:

1. On the server, make a user that can do nothing but deploy:

```bash
sudo useradd -m -G docker deploy && sudo chown -R deploy /opt/stratify
```

2. On your computer, make a key for it, and put the **public** half in `/home/deploy/.ssh/authorized_keys` on the server, on one line after this text: `command="/opt/stratify/scripts/deploy.sh \"$SSH_ORIGINAL_COMMAND\"",no-pty,no-port-forwarding,no-agent-forwarding`

```bash
ssh-keygen -t ed25519 -N "" -f stratify-deploy
```

3. In GitHub, Settings, Environments, make `staging` and `production`. In each: variable `DEPLOY_HOST`, variable `DEPLOY_KNOWN_HOSTS` (from `ssh-keyscan <host>`; compare it with the fingerprint the provider shows), secret `DEPLOY_SSH_KEY` (the private half). For `production`, add yourself as required reviewer. On a private repository, required reviewers may need a paid GitHub plan; without one, simply do not start it by accident.
4. Delete the private key from your computer.

The user can reach Docker, which is as good as administrator on that server. That is why the key may only start one script.

## Backups

`scripts/backup.sh` writes the database and files, AES-256 encrypted with `BACKUP_PASSPHRASE`, and reads the result back before it counts. `BACKUP_REMOTE` copies it to another provider with rclone; local copies older than `BACKUP_KEEP_DAYS` (30) are cleared. Let the other provider expire its copies as well. If 26 hours pass without one, an email goes out. Schedule it with `crontab -e`:

```
30 2 * * * cd /opt/stratify && scripts/backup.sh >> backups/log 2>&1
```

Keep the passphrase and `ENCRYPTION_KEY` apart from the copies. At one backup a day, up to 24 hours of work can be lost; say so to pilot customers. With S3 storage the script covers only the database: turn on versioning in the bucket.

Restore into a new installation with the same `ENCRYPTION_KEY`:

```bash
scripts/restore.sh backups/<file>.tar.enc
```

It refuses a database that has users, and opens every document at the end. Rehearse monthly with `scripts/test-restore.sh`.

## If the machine is lost

Expect one to two hours, most of it for the new machine and the DNS change (not rehearsed on a server), and up to 24 hours of lost work.

1. New machine with Docker; clone the repository at the same version.
2. `.env` from the password manager, with the same `ENCRYPTION_KEY`.
3. Fetch the newest backup and run `scripts/restore.sh`.
4. Point the domain at the new machine and run `docker compose up -d --wait`.
5. Tell customers which hours are missing. Stripe is asked again within 6 hours. Bills sent to accounting after the backup are found there and not added twice, but show as "already there".

## Watch

The installation emails `ALERT_EMAIL` within 5 minutes when documents wait longer than 15 minutes, an error appears in the logs, less than 20% of the disk is free, or the last backup is over 26 hours old. It repeats after 12 hours and says when the trouble is over.

It cannot report its own death. **Set up one outside monitor** (many are free for one address) on `https://<domain>/api/v1/status`: it answers 200 only if the database, the queue and the reading worker all work. Alert after 2 minutes. A stopped reader shows after about 3 minutes, a stopped database at once.

Figures for graphs are at `/metrics`, inside the network, with `METRICS_TOKEN`. Logs are JSON, rotated at 200 MB per service. Still to choose, because it needs an account: a service that keeps logs off the machine.

## Replace secrets

- **Encryption key:** move the old one to `ENCRYPTION_KEYS_RETIRED`, set a new `ENCRYPTION_KEY`, restart. Old files stay readable; new ones use the new key. Then `python -m app.admin reencrypt` and `python -m app.verify_storage` in the worker; at 0 unusable, remove the old key and restart. Rehearsed on 28 December 2026.
- **Database and Redis passwords:** change in PostgreSQL (`ALTER ROLE`) and `.env`, restart.
- **Stripe, SMTP, AI, object storage, deployment key:** create new, change `.env`, restart, revoke old.

## Object storage

Documents are on the server's disk by default, encrypted. For a pilot that is enough and is covered by the backup. Move to a bucket when the disk passes about 100 GB or you want a second server:

`STORAGE_BACKEND=s3`, `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`. Keep the bucket private, and give the key only reading, writing, deleting and listing in that one bucket. Without listing, a missing file looks like a refusal. Files are encrypted before they leave, and by the service again; set `S3_SERVER_SIDE_ENCRYPTION=false` for a service that refuses that. No public or signed links are ever made.

Tried on 28 December 2026 against SeaweedFS, an S3-compatible server, on this computer: store, open, change the encryption key, delete, lost file, store unreachable. **Not tried with Amazon, Cloudflare or another provider.** There is no tool yet to move existing files from disk to a bucket.

## Which hosting

What the product needs, measured here: the worker peaked at 1.41 GB with two scans at once, and everything together fits in 4 GB while scans are read one at a time.

| Option | Staging, a month | Pilot, a month | Judgement |
|---|---|---|---|
| **DigitalOcean, one machine** | 2 cores, 4 GB: **$24** | 4 cores, 8 GB: **$48** + $14.40 daily machine backups | **Recommended.** Simple, in the United States and Europe, one bill |
| Hetzner, one machine | Not priced | €30.49 to €35.99 in Germany, €62.99 in the United States | Cheapest for customers in the EU |
| Render, managed services | About $25 web + $25 api + $85 worker + $40 database = $175 | More | Less to look after, about seven times the price. The worker needs the 4 GB size |
| AWS with managed database, cache and load balancer | Not priced | Not priced | Not before customers ask for it: more parts, and each is billed |

The Render sum leaves out the queue, the scheduler and disks, and its prices come from a [page that was about nine months old](https://render.com/pricing).

**Lowest cost that works:** the $24 machine for staging with `WORKER_CONCURRENCY=1`. It is billed by the second, so remove it between tests. Do not use 2 GB: one scan and the database do not fit together.

| Item, for the pilot | A month |
|---|---|
| Machine and its backups ([DigitalOcean](https://www.digitalocean.com/pricing/droplets), read 27 December 2026) | $62.40 |
| Copies of our own backups elsewhere: [Backblaze B2](https://www.backblaze.com/cloud-storage/pricing) or [Cloudflare R2](https://developers.cloudflare.com/r2/pricing/), first 10 GB free | $0 to $2 |
| Email: [Resend](https://resend.com/pricing), up to 3,000 a month and 100 a day free, then $20 | $0 to $20 |
| Domain | **Assumed** $1 to $2 |
| Outside monitor | **Assumed** free |
| **Together** | **About $65 to $85** |
| Staging, if left on all month | $24 |

Prices are without tax. Nothing was bought.

One such machine is ample for a pilot. A scan took 3.6 processor-seconds on an Apple M3; **assuming** a rented core is three times slower, four cores at half load would read about 400,000 scans a month. That is arithmetic, not a test on a server.
