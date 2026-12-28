"""Week 0 of the pilot: is it right, and is checking faster than typing? (docs/launch/PILOT_PLAN.md)

    make pilot DO=start      make the folder and the sheet for the answers
    make pilot DO=freeze     lock the answers, make two fair piles and the timing sheet
    make pilot DO=read       let the software read each invoice once, and lock what it said
    make pilot DO=report     compare, against pass marks fixed in this file
    make pilot DO=errors     list every wrong value. From then on this pile no longer counts as unseen

Everything stays in backend/data/pilot, which Git ignores. Nothing is sent anywhere: the reader's AI option is not used.
The order is enforced: the software may not read before the answers are locked, and locked files may not change.
"""
import argparse
import csv
import hashlib
import json
import random
import statistics
import sys
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.core.errors import AppError
from app.extraction import engine
from app.extraction.types import UnreadableDocument
from app.services.intake import sniff
from evals.external import CRITICAL, same

HOME = Path(__file__).resolve().parents[1] / "data" / "pilot"
KEYS = {"supplier": "vendor_name", "number": "invoice_number", "date": "issue_date", "currency": "currency", "total": "total", "tax": "tax"}
EXPORT = {"supplier": "vendor", "number": "document_number", "date": "document_date", "currency": "currency", "total": "total", "tax": "tax"}
ANSWERS = ["file", *KEYS]
TIMING = ["file", "pile", "way", "person", "turn", "seconds", *KEYS]
WANT, SUPPLIERS = 40, 10


class Stop(Exception):
    """What is missing, in words the owner can act on."""


def sheet(path: Path, columns: list[str]) -> list[dict[str, str]]:
    if not path.exists():
        raise Stop(f"{path.name} is missing.")
    text = path.read_text(encoding="utf-8-sig")
    rows = list(csv.DictReader(text.splitlines(), dialect=csv.Sniffer().sniff(text.splitlines()[0], ",;\t")))
    if not rows or set(columns) - set(rows[0]):
        raise Stop(f"{path.name} must have the columns {', '.join(columns)} and at least one row.")
    return [{k: (r[k] or "").strip() for k in columns} for r in rows]


def write(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as f:  # the mark makes Excel read accents
        w = csv.DictWriter(f, columns, restval="")
        w.writeheader()
        w.writerows(rows)


def tidy(row: dict[str, str], where: str) -> dict[str, str]:
    """The six values in one form. A value that can be read two ways is refused, not guessed."""
    out = {KEYS[k]: row[k] for k in KEYS}
    out["currency"] = row["currency"].upper()
    if row["currency"] and (len(row["currency"]) != 3 or not row["currency"].isalpha()):
        raise Stop(f"{where}: the currency must be three letters, such as USD.")
    if row["date"]:
        try:
            out["issue_date"] = date.fromisoformat(row["date"]).isoformat()
        except ValueError:
            raise Stop(f"{where}: write the date as 2027-01-31. (In Excel, format the column as Text first.)") from None
    for k in ("total", "tax"):
        if row[k]:
            try:
                out[k] = str(Decimal(row[k]))
            except InvalidOperation:
                raise Stop(f"{where}: write {k} as 1234.50, without a sign or separators.") from None
    return out


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def documents(home: Path) -> dict[str, Path]:
    return {p.name: p for p in sorted((home / "documents").glob("*")) if p.is_file() and not p.name.startswith(".")}


def about(home: Path) -> dict:
    if not (home / "about.json").exists():
        raise Stop("Begin with: make pilot DO=start")
    a = json.loads((home / "about.json").read_text())
    if date.fromisoformat(a["delete_by"]) < date.today():
        raise Stop(f"These documents had to be deleted by {a['delete_by']}. Delete the folder backend/data/pilot.")
    return a


def locked(home: Path) -> dict:
    """The locked piles, after checking that neither answers nor documents were changed since."""
    if not (home / "frozen.json").exists():
        raise Stop("The answers are not locked yet: make pilot DO=freeze")
    f = json.loads((home / "frozen.json").read_text())
    if digest(home / "answers.csv") != f["answers"]:
        raise Stop("answers.csv was changed after it was locked, so the result would mean nothing. Put the locked version back, or begin again with new invoices.")
    found = documents(home)
    changed = [n for n, d in f["documents"].items() if n not in found or digest(found[n]) != d]
    if changed:
        raise Stop(f"Documents changed or missing since the answers were locked: {', '.join(changed)}")
    return f


def start(home: Path, args) -> None:
    if (home / "frozen.json").exists():
        raise Stop("This pilot has begun. For another one, move the folder away first.")
    (home / "documents").mkdir(parents=True, exist_ok=True)
    (home / "practice").mkdir(exist_ok=True)
    if not (home / "about.json").exists():
        if not args.permission or not args.delete_by:
            raise Stop("Say who allowed it and when the documents will be deleted:\n"
                       "  make pilot DO=start PERMISSION='signed by A. Example, Example Books, 2027-01-05' DELETE_BY=2027-02-28")
        try:
            date.fromisoformat(args.delete_by)
        except ValueError:
            raise Stop("Write DELETE_BY as 2027-02-28.") from None
        (home / "about.json").write_text(json.dumps({"permission": args.permission, "delete_by": args.delete_by}, indent=1))
    found = documents(home)
    path = home / "answers.csv"
    old = {r["file"]: r for r in sheet(path, ANSWERS)} if path.exists() else {}
    if found:
        write(path, ANSWERS, [old.get(n, {"file": n}) for n in found])
    print(f"1. Put {WANT} invoices from at least {SUPPLIERS} suppliers in backend/data/pilot/documents ({len(found)} there), and 5 others in 'practice'. Take them as they come.\n"
          "2. Run this again. It writes answers.csv with one line for each invoice.\n"
          "3. Fill in answers.csv by reading the invoices, before the software has seen them. Leave a value empty if it is not printed.\n"
          "   A second person checks 10 lines.\n4. make pilot DO=freeze")


def freeze(home: Path, args) -> None:
    about(home)
    if (home / "frozen.json").exists():
        raise Stop("Already locked.")
    found = documents(home)
    rows = sheet(home / "answers.csv", ANSWERS)
    if sorted(r["file"] for r in rows) != sorted(found):
        raise Stop("answers.csv and the folder do not list the same files: " + ", ".join(sorted({r["file"] for r in rows} ^ set(found)) or ["a file is listed twice"]))
    twice = len({digest(p) for p in found.values()}) < len(found)
    if twice:
        raise Stop("The same invoice is there twice under two names.")
    for i, r in enumerate(rows, 2):
        t = tidy(r, f"answers.csv line {i}")
        if not t["vendor_name"] or not t["total"]:
            raise Stop(f"answers.csv line {i}: supplier and total are needed.")
    by_chance = {r["file"]: hashlib.sha256(r["file"].encode()).hexdigest() for r in rows}
    # Neighbours go to different piles, so both get the same suppliers and the same number.
    order = sorted(rows, key=lambda r: (r["supplier"].casefold(), by_chance[r["file"]]))
    pile = {r["file"]: "AB"[i % 2] for i, r in enumerate(order)}
    timing = []
    for person, typed in ((1, "A"), (2, "B")):
        # One begins with typing and the other with checking, so getting tired or used to it does not favour one way.
        for part, way in enumerate(("typing", "stratify") if person == 1 else ("stratify", "typing")):
            mine = sorted((f for f, p in pile.items() if (p == typed) == (way == "typing")), key=by_chance.get)
            timing += [{"file": f, "pile": pile[f], "way": way, "person": person, "turn": part * len(rows) + n} for n, f in enumerate(mine, 1)]
    write(home / "timing.csv", TIMING, timing)
    (home / "frozen.json").write_text(json.dumps({"at": datetime.now(UTC).isoformat(timespec="seconds"), "answers": digest(home / "answers.csv"),
                                                  "documents": {n: digest(p) for n, p in found.items()}, "piles": pile}, indent=1))
    print(f"Locked: {len(rows)} invoices from {len({r['supplier'].casefold() for r in rows})} suppliers.\nNext: make pilot DO=read\n"
          "Then two people work through timing.csv from top to bottom, each their own lines, after five practice invoices.\n"
          "typing: open the invoice, type it into the accounting software, save. stratify: upload, check, approve, and import or send it.\n"
          "Write the seconds from opening to finished. For typing, also write the values that were typed. For stratify leave them empty and export\n"
          "the approved documents from Stratify as CSV into this folder, as export.csv.")


def read(home: Path, args) -> None:
    about(home)
    frozen = locked(home)
    first = not (home / "first_reading.json").exists()
    out = {}
    for name, path in documents(home).items():
        if name not in frozen["documents"]:
            continue
        data, began = path.read_bytes(), datetime.now(UTC)
        try:
            r = engine.run(data, sniff(data, name))  # use_ai stays off
            out[name] = {"values": {k: f.value for k, f in r.fields.items()}, "ready": engine.is_clean(r, 0.85)}
        except (UnreadableDocument, AppError) as exc:
            out[name] = {"values": {}, "ready": False, "refused": getattr(exc, "code", "failed")}
        out[name]["seconds"] = round((datetime.now(UTC) - began).total_seconds(), 2)
    target = home / ("first_reading.json" if first else "later_reading.json")
    target.write_text(json.dumps({"at": datetime.now(UTC).isoformat(timespec="seconds"), "looked_at_errors_before": (home / "opened").exists(), "documents": out}, indent=1))
    print(f"Read {len(out)} invoices. " + ("This first reading is kept and is the one that counts." if first else
          "Saved as a later reading. It shows whether a repair helped; the first reading still counts.") + "\nNext: time both ways (timing.csv), then make pilot DO=report")


def interval(ratios: list[float]) -> tuple[float, float]:
    """Where the middle ratio would fall in 95 of 100 repetitions with other invoices like these."""
    rng = random.Random(1)
    middles = sorted(statistics.median(rng.choices(ratios, k=len(ratios))) for _ in range(4000))
    return middles[100], middles[3899]


def gate(value: float | None, good: float, poor: float, higher: bool = True) -> str:
    if value is None:
        return "not measured"
    if not higher:
        value, good, poor = -value, -good, -poor
    return "go on" if value >= good else "repair" if value >= poor else "stop"


def wrong(truth: dict, got: dict, names=CRITICAL) -> list[str]:
    return [f for f in names if not same(f, got.get(f), truth[f])]


def measure(home: Path, reading: str = "first_reading.json") -> dict:
    """Every figure of the report, from the locked files."""
    locked(home)
    truth = {r["file"]: tidy(r, f"answers.csv, {r['file']}") for r in sheet(home / "answers.csv", ANSWERS)}
    if not (home / reading).exists():
        raise Stop("The software has not read them yet: make pilot DO=read")
    seen = json.loads((home / reading).read_text())["documents"]
    n = len(truth)
    bad = {f: wrong(t, seen[f]["values"]) for f, t in truth.items()}
    ready = [f for f in truth if seen[f]["ready"]]
    m = {"documents": n, "suppliers": len({t["vendor_name"].casefold() for t in truth.values()}),
         "ready": len(ready), "ready_wrong": sum(bool(bad[f]) for f in ready),
         "all_right": sum(not b for b in bad.values()), "values": n * len(CRITICAL), "values_right": n * len(CRITICAL) - sum(map(len, bad.values())),
         "right": {f: sum(f not in b for b in bad.values()) for f in CRITICAL},
         "tax_right": sum(same("tax", seen[f]["values"].get("tax"), t["tax"]) for f, t in truth.items()),
         "computer_seconds": statistics.median(d["seconds"] for d in seen.values()), "bad": bad, "seen": seen, "truth": truth}
    exported = {}
    if (home / "export.csv").exists():
        for r in sheet(home / "export.csv", ["file_name", *EXPORT.values()]):
            exported[r["file_name"]] = tidy({k: r[v].lstrip("'") for k, v in EXPORT.items()}, f"export.csv, {r['file_name']}")
    seconds, left, checked = {"typing": {}, "stratify": {}}, {"typing": 0, "stratify": 0}, {"typing": 0, "stratify": 0}
    for i, r in enumerate(sheet(home / "timing.csv", TIMING), 2):
        if r["way"] not in seconds or r["file"] not in truth:
            raise Stop(f"timing.csv line {i}: unknown way or file. Only fill in the seconds and the values.")
        if r["seconds"]:
            try:
                s = float(r["seconds"])
            except ValueError:
                s = 0
            if s <= 0:
                raise Stop(f"timing.csv line {i}: write the seconds as a number, such as 95.")
            seconds[r["way"]][r["file"]] = s
        final = tidy(r, f"timing.csv line {i}") if any(r[k] for k in KEYS) else exported.get(r["file"]) if r["way"] == "stratify" else None
        if final:
            checked[r["way"]] += 1
            left[r["way"]] += len(wrong(truth[r["file"]], final))
    both = sorted(seconds["typing"].keys() & seconds["stratify"].keys())
    ratios = [seconds["stratify"][f] / seconds["typing"][f] for f in both]
    m |= {"timed_both": len(both), "typing": statistics.median(seconds["typing"][f] for f in both) if both else None,
          "stratify": statistics.median(seconds["stratify"][f] for f in both) if both else None,
          "mean_saved": statistics.mean(seconds["typing"][f] - seconds["stratify"][f] for f in both) if both else None,
          "ratio": statistics.median(ratios) if both else None, "ratio_range": interval(ratios) if len(both) >= 10 else None, "left": left, "checked": checked}
    # The marks of PILOT_PLAN.md. Change them there and here before a pilot begins, never after.
    enough = len(both) == n
    m["gates"] = {
        "Wrong key value in an invoice shown as ready": (f"{m['ready_wrong']} of {len(ready)} ready", gate(m["ready_wrong"], 0, 1, higher=False)),
        "Totals right, before correction": (f"{m['right']['total']} of {n}", gate(m["right"]["total"] / n, 0.98, 0.95)),
        "Every key value right, before correction": (f"{m['all_right']} of {n}", gate(m["all_right"] / n, 0.85, 0.70)),
        "Ready without a question": (f"{len(ready)} of {n}", gate(len(ready) / n, 0.60, 0.30)),
        "Checking time against typing, middle invoice": (f"{m['ratio']:.0%}" if both else "", gate(m["ratio"] if enough else None, 0.70, 1.0, higher=False)),
        "Wrong key values left after a person": (f"Stratify {left['stratify']} in {checked['stratify']}, typing {left['typing']} in {checked['typing']}",
                                                 "not measured" if min(checked.values()) < n else "go on" if left["stratify"] <= left["typing"] else "stop")}
    results = [g for _, g in m["gates"].values()]
    unfinished = "not measured" in results or n < WANT or m["suppliers"] < SUPPLIERS
    m["verdict"] = "stop" if "stop" in results else "not finished" if unfinished else "repair" if "repair" in results else "go on"
    return m


def report(home: Path, args) -> None:
    a, m, n = about(home), measure(home), 0
    n = m["documents"]
    lines = [f"# Pilot, week 0: {date.today().isoformat()}", "", f"Verdict: {m['verdict']}", "",
             f"{n} invoices from {m['suppliers']} suppliers. Permission: {a['permission']}. To be deleted by {a['delete_by']}.", ""]
    if n < WANT or m["suppliers"] < SUPPLIERS:
        lines += [f"**Too few for a verdict:** the plan asks for {WANT} invoices from {SUPPLIERS} suppliers.", ""]
    lines += ["| Measure | Result | Mark |", "|---|---|---|", *(f"| {k} | {v} | {g} |" for k, (v, g) in m["gates"].items()), "",
              f"**Reading, first contact:** {m['values_right']} of {m['values']} key values right ({m['values_right'] / m['values']:.1%}). " +
              ", ".join(f"{f.replace('_', ' ')} {m['right'][f]}" for f in CRITICAL) + f", tax {m['tax_right']}, of {n} each.", ""]
    if m["ready"] and not m["ready_wrong"]:
        lines += [f"None of {m['ready']} ready invoices was wrong. With so few, the true rate could still be about {1 - 0.05 ** (1 / m['ready']):.0%}.", ""]
    if m["timed_both"]:
        r = f" With other invoices like these, between {m['ratio_range'][0]:.0%} and {m['ratio_range'][1]:.0%} (95 of 100 times)." if m["ratio_range"] else ""
        lines += [f"**Time, {m['timed_both']} invoices timed both ways:** typing took {m['typing']:.0f} s and Stratify {m['stratify']:.0f} s for the middle invoice of each. "
                  f"Compared invoice by invoice, Stratify took {m['ratio']:.0%} of the typing time.{r}", ""]
        if m["ratio_range"] and m["ratio_range"][0] < 1 < m["ratio_range"][1]:
            lines += ["This does not show that either way is faster.", ""]
    each = float(args.monthly_cost) / args.month if args.monthly_cost and args.month else None
    lines += [f"**Our cost:** ${each:.3f} an invoice, at ${args.monthly_cost} and {args.month} invoices a month. "
              f"Reading took {m['computer_seconds']:.1f} s of computer time. AI was not used."
              if each else "**Our cost:** not worked out. Add MONTHLY_COST and MONTH from real bills.", ""]
    if m["mean_saved"] is not None and args.month and args.hourly:
        hours = m["mean_saved"] * args.month / 3600
        lines += [f"**Estimate, not a measurement:** {hours:.1f} hours a month at {args.month} invoices, worth ${hours * float(args.hourly):.0f} at ${args.hourly} an hour"
                  + (f", ${hours * float(args.hourly) - float(args.price):.0f} after the price of ${args.price}." if args.price else "."), ""]
    if (home / "opened").exists():
        lines += ["The errors were looked at. A repair made since then has to be tested on other invoices.", ""]
    if (home / "later_reading.json").exists():
        later = measure(home, "later_reading.json")
        lines += [f"After repairs, on the same invoices and so no proof: {later['values_right']} of {later['values']} key values right, "
                  f"{later['ready']} ready, {later['ready_wrong']} of them wrong.", ""]
    lines += ["Still to ask: are they satisfied, and will they pay? A person approves every invoice, whatever this says."]
    (home / "report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def errors(home: Path, args) -> None:
    m = measure(home)
    (home / "opened").touch()
    for f, names in m["bad"].items():
        where, got = "SHOWN AS READY" if m["seen"][f]["ready"] else "sent to a person", m["seen"][f]["values"]
        for k in names:
            print(f"{f} | {k} | printed {m['truth'][f][k] or '(nothing)'} | read {got.get(k) or '(nothing)'} | {where}")
    print("These invoices have now been looked at. Test repairs on others.")


def main(argv: list[str] | None = None, home: Path = HOME) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("do", choices=["start", "freeze", "read", "report", "errors"])
    p.add_argument("--permission")
    p.add_argument("--delete-by")
    p.add_argument("--month", type=int, help="invoices a month")
    p.add_argument("--hourly", help="cost of an hour of work, in dollars")
    p.add_argument("--price", help="price of the plan a month")
    p.add_argument("--monthly-cost", help="our bills for a month")
    args = p.parse_args([a for a in (sys.argv[1:] if argv is None else argv) if a])
    try:
        globals()[args.do](home, args)
    except Stop as why:
        sys.exit(f"Stopped. {why}")


if __name__ == "__main__":
    main()
