# Credentials published in Git history

`.env` and `frontend/.env` were committed on 27 October 2025 (`e5636259`) and removed on 6 December 2026 (`3917d17e`). The repository is public, so the values must be treated as known to everyone, whatever is done to the history. No values are printed here.

## What was found

Every commit on every branch was scanned with gitleaks 8.30.1 (275 MB, 27 December 2026), and each value was then searched for everywhere else.

| Name | File | What it is | Rotate? |
|---|---|---|---|
| `ENCRYPTION_KEY` | `frontend/.env` | A real 256-bit key | **Yes, if it was ever used.** This version refuses to start with it |
| `JWT_SECRET_KEY` | `frontend/.env` | A real random secret. Whoever has it can sign in as anyone on an installation of the old version that uses it | **Yes, if the old version runs anywhere** |
| `POSTGRES_PASSWORD` | `frontend/.env`, old `docker-compose.yml` | An easily guessed word based on the product name | **Yes, if any database that can be reached uses it** |
| OpenAI, Anthropic, Stripe, AWS, Pinecone, Supabase | `.env`, `frontend/.env`, `env.example` | Placeholders such as "your-key-here" | No |
| Next.js build key | `frontend/.next/` | Made by each build, and only for that build | No |

Nothing in the current branch contains any of them. The current code has no JWT secret at all: sessions are random and stored hashed.

## What to do

**The one question:** did the *old* version of Stratify (before December 2026) ever run anywhere other people could reach, or did you use one of these values in something else? If not, nothing has to be replaced: say so, and steps 5 and 6 of the checklist are done.

What the code shows, checked in every commit on `main`:

| Value | Did the old code use it? | So |
|---|---|---|
| `ENCRYPTION_KEY` | **Never.** No published version reads it | Only matters if you put the same value into another program |
| `JWT_SECRET_KEY` | Yes, to sign logins. Without it, the old code used a default that is just as public | Matters if the old API could be reached |
| `POSTGRES_PASSWORD` | Yes, written into the old `docker-compose.yml`, which also opened port 5432 | Matters if that database could be reached |

GitHub itself had no secrets, variables, environments, deployments or workflow runs on 28 December 2026.

### Step 1. Find out

On your own computer. It compares settings files you name with the published values and prints no value:

```bash
scripts/launch.sh keys
```

Then look in every hosting account you have used. Look for a project named like Stratify, or for the three names above.

| Service | Where |
|---|---|
| Vercel | [vercel.com/dashboard](https://vercel.com/dashboard), project, Settings, Environment Variables |
| Render | [dashboard.render.com](https://dashboard.render.com), service, Environment; also PostgreSQL |
| Railway | [railway.com/dashboard](https://railway.com/dashboard), project, service, Variables |
| Heroku | [dashboard.heroku.com](https://dashboard.heroku.com/apps), app, Settings, Reveal Config Vars |
| Supabase | [supabase.com/dashboard](https://supabase.com/dashboard), project, Settings, Database and Edge Functions |
| AWS | EC2, ECS, RDS and Secrets Manager, in **every region** you used |
| Any server | `docker ps` for a container named like stratify, and `ls ~/*/.env` |

Nothing found in any of them: finished. Otherwise do the step for each value you found.

### Step 2. The simplest repair: switch the old version off

The old version has other faults too ([CURRENT_STATE_AUDIT.md](CURRENT_STATE_AUDIT.md)). If nobody needs it, delete the service at the host, and its database once you have saved what you need. On a server, in the old folder:

```bash
docker compose down
```

All three values are then dead. Skip steps 3 to 5.

### Step 3. `JWT_SECRET_KEY`, if the old version has to stay

Whoever has it can sign in as anybody. Make a new one:

```bash
openssl rand -base64 48
```

Put it in the host's settings as `JWT_SECRET_KEY` and restart the API. Everybody is signed out, and logins forged with the old value stop working. Check: a browser that was signed in must be asked to sign in again. Then look through the user list for accounts and changes you do not know.

### Step 4. `POSTGRES_PASSWORD`

Make a new one:

```bash
openssl rand -hex 24
```

Connect to the database as its administrator, and type the new password when asked, so that it is not kept in a history file. Replace `ROLE` by the name in `POSTGRES_USER`:

```bash
docker compose exec postgres psql -U ROLE -c '\password ROLE'
```

With a hosted database use the host's own "reset password". Then change `POSTGRES_PASSWORD` **and** the password inside `DATABASE_URL`, and restart. Changing only the setting does nothing to a database that already exists.

Check from **another** network that the port is closed; this must fail or time out:

```bash
nc -vz -w 3 YOUR-SERVER 5432
```

If it was open, treat what was in the database as seen by others.

### Step 5. `ENCRYPTION_KEY`, only if another program uses the value

Replace it there, following that program's instructions for changing keys. The new version of Stratify refuses to start with the published key. If you ever have to change the key of the *new* version: set a new one (`openssl rand -base64 32 | tr '+/' '-_'`), put the old one in `ENCRYPTION_KEYS_RETIRED`, restart, and run

```bash
docker compose exec worker python -m app.admin reencrypt
```

```bash
docker compose exec worker python -m app.verify_storage
```

When the second reports 0 unusable, remove the old key and restart.

### Step 6. Write it down

Run `scripts/launch.sh keys` again and answer its last question. It notes the date.

## Checklist for the repository

| | Step | Who | State |
|---|---|---|---|
| 1 | Find every published value | | Done: all commits scanned |
| 2 | No secret in tracked files or new commits | | Done, repeated 28 December 2026 |
| 3 | The published encryption key is refused at start | | Done |
| 4 | Rotation works | | Done: rehearsed in containers, old key removed, every file opened |
| 5 | Check whether the values were ever used | **You** | Done: the owner confirmed on 28 December 2026 that they were local development values, never deployed or used elsewhere |
| 6 | Replace those that were | **You** | Not needed, see 5 |
| 7 | Visibility | **You** | Decided on 28 December 2026: stays public. The old values stay readable, so 5 and 6 matter all the more |
| 8 | Look for copies: GitHub, Insights, Forks | **You** | 0 forks on 28 December 2026 |
| 9 | Decide on rewriting the history | **You** | Open; my advice is no, once 5 to 7 are done |
| 10 | Run `make hooks` on every computer used for this project | **You** | Open |
| 11 | Two-factor sign-in on the GitHub account; remove old access tokens and deploy keys | **You** | Open |
| 12 | After the draft pull request: `secrets` job green. Protect `main` so that checks must pass (free for a public repository) | **You** | Open |

## Rewriting the history: your decision

It has not been rewritten, and it was not needed to make the project safe: once a value is replaced, the old one is useless. Rewriting would tidy the repository (it would also remove about 270 MB of build output), but it changes every commit id, needs a force-push, breaks existing clones, and does not reach copies that others already made or that GitHub still caches. If you want it, say so. It would be done with `git filter-repo` on a fresh mirror, with a backup first, followed by a request to GitHub support to clear cached views.

## So that it does not happen again

| Check | When |
|---|---|
| `make hooks` turns on a check of every commit on your computer. It also refuses `.env` files | Once per clone |
| `make secrets` scans the files and the commits that are not on `main` yet | Any time |
| The `secrets` job in CI scans every commit; `.gitleaksignore` lists only this known leak | Every pull request, and weekly |
| GitHub's own secret scanning and push protection | Already on. It recognizes providers' keys, not random secrets like these, so it would not have caught them |
