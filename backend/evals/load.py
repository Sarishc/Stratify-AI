"""Measure a running local installation:  python -m evals.load http://localhost:3000 http://localhost:8025

Signs up its own account, uploads a batch of invented documents, then reads the usual pages as many people at once.
Needs RATE_LIMIT_ENABLED=false. Prints measured figures only.
"""
import asyncio
import random
import re
import secrets
import statistics
import sys
import time

import httpx

from evals.corpus import classic, make, scan

APP, MAIL = sys.argv[1], sys.argv[2]
DIGITAL, SCANNED, PEOPLE, SECONDS = 80, 16, 25, 15


def show(name: str, ms: list[float], extra: str = "") -> None:
    ms.sort()
    print(f"{name:<34} n={len(ms):<5} median={statistics.median(ms):6.0f} ms  p95={ms[int(len(ms) * .95) - 1]:6.0f} ms  {extra}")


async def account(c: httpx.AsyncClient) -> None:
    email, password = f"load-{secrets.token_hex(5)}@e2e.example", secrets.token_urlsafe(16)
    (await c.post("/auth/register", json={"email": email, "password": password, "full_name": "Load test"})).raise_for_status()
    async with httpx.AsyncClient(base_url=MAIL) as mail:
        for _ in range(60):
            found = (await mail.get("/api/v1/search", params={"query": f'to:"{email}"'})).json()["messages"]
            if found:
                break
            await asyncio.sleep(0.5)
        text = (await mail.get(f"/api/v1/message/{found[0]['ID']}")).json()["Text"]
    token = re.search(r"#token=(\S+)", text)[1]
    (await c.post("/auth/verify-email", json={"token": token, "password": password})).raise_for_status()
    me = (await c.post("/organizations", json={"name": "Load test"})).json()
    c.headers["X-Org-Id"] = me["organizations"][0]["id"]


async def main() -> None:
    rng = random.Random(5)
    files = [("files", (f"{i}.pdf", classic(make(rng, "invoice")))) for i in range(DIGITAL)]
    files += [("files", (f"s{i}.jpg", scan(classic(make(rng, "invoice")), rng))) for i in range(SCANNED)]
    rng.shuffle(files)
    async with httpx.AsyncClient(base_url=f"{APP}/api/v1", timeout=60, headers={"X-Requested-With": "stratify"},
                                 limits=httpx.Limits(max_connections=PEOPLE)) as c:
        await account(c)
        uploads: list[float] = []

        async def send(batch):
            t = time.perf_counter()
            r = await c.post("/documents", files=batch)
            r.raise_for_status()
            assert all(x["outcome"] == "accepted" for x in r.json()), r.text
            uploads.append((time.perf_counter() - t) * 1000)

        start = time.perf_counter()
        await asyncio.gather(*(send(files[i:i + 8]) for i in range(0, len(files), 8)))
        sent = time.perf_counter() - start
        while True:
            waiting = sum([(await c.get("/documents", params={"status": s, "limit": 1})).json()["total"] for s in ("queued", "processing")])
            if not waiting:
                break
            if time.perf_counter() - start > 400:
                sys.exit(f"{waiting} documents still waiting after 400 seconds")
            await asyncio.sleep(0.5)
        took = time.perf_counter() - start
        show("Upload, 8 files per request", uploads, f"all sent in {sent:.1f} s")
        print(f"{DIGITAL} digital and {SCANNED} scanned documents read in {took:.1f} s: {(DIGITAL + SCANNED) / took * 60:.0f} a minute")
        failed = (await c.get("/documents", params={"status": "failed", "limit": 1})).json()["total"]
        print(f"Failed: {failed}")

        some = (await c.get("/documents", params={"limit": 50})).json()["items"]
        stop, times, errors = time.perf_counter() + SECONDS, {}, 0

        async def person():
            nonlocal errors
            while time.perf_counter() < stop:
                d = random.choice(some)["id"]
                for name, path in (("Overview", "/metrics?days=30"), ("Library", "/documents?limit=25"), ("Search", "/documents?q=INV-1"),
                                   ("One document", f"/documents/{d}"), ("Page picture", f"/documents/{d}/pages/1")):
                    t = time.perf_counter()
                    r = await c.get(path)
                    errors += r.status_code != 200
                    times.setdefault(name, []).append((time.perf_counter() - t) * 1000)

        await asyncio.gather(*(person() for _ in range(PEOPLE)))
        print(f"\n{PEOPLE} people reading without pause for {SECONDS} s: {sum(map(len, times.values())) / SECONDS:.0f} requests a second, {errors} errors")
        for name, ms in times.items():
            show(name, ms)


asyncio.run(main())
