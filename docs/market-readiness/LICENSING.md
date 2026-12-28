# License and visibility of the source

Facts were checked on 28 December 2026. This is not legal advice.

## Your own code

- The repository is **public** and has no license file. GitHub shows 0 forks and 0 stars.
- The old README, still on `main`, says "MIT License - see LICENSE file for details". No such file ever existed.
- Without a license, nobody else gets permission to use the code. But a copy taken while the README said MIT gives its holder an argument, and that cannot be taken back.
- All 35 commits carry your name (two addresses). If anyone else wrote part of it, get their written consent first.

## Recommendation: make the repository private before the first customer

1. You are selling a hosted service, not code. A public repository gives competitors the reading rules, which took most of the work, and earns nothing back.
2. It also holds the leaked `.env` files. Private stops new readers; it does not undo old copies, so the keys still have to be replaced.
3. Going public later is easy. Going back is not.

Costs of private: forks and stars are cut off (there are none), and GitHub Actions minutes are limited on private repositories (2,000 a month on the Free plan; one run of our checks is estimated at 25 minutes, so about 80 runs). GitHub's secret scanning for private repositories is a paid extra; ours runs in CI and before each commit anyway.

To do it: GitHub, Settings, General, Danger Zone, Change visibility. **Decided on 28 December 2026: it stays public for now.** Until that changes, the reading rules can be read by everyone. If you follow this advice later, the history on GitHub up to then may already have been copied. Then correct the MIT line on `main`, which merging this branch does.

If you prefer open source, choose the license on purpose: AGPL-3.0 makes anyone who hosts a changed version publish it; MIT lets a competitor sell it.

## Code we build on

| License | Parts | What it asks of a hosted service |
|---|---|---|
| MIT, BSD, Apache-2.0, ISC, PSF | Nearly everything, including the text reader and its models (RapidOCR and PP-OCR, Apache-2.0) | Keep the notices if you hand out copies |
| LGPL-3.0 | `psycopg` (database driver), `libvips` (inside Next.js image tools) | Used unchanged, as separate libraries. Nothing while hosted; if you ever ship an installer, include their license and let people swap them |
| MPL-2.0 | `certifi`, `tqdm` | Publish changes to those files; we made none |
| CC-BY-4.0 | `caniuse-lite` | Attribution |
| OFL-1.1 | Two fonts | Do not sell the fonts on their own |

No GPL or AGPL part. The test documents have their own licenses, listed in [EVALUATION.md](EVALUATION.md); they are downloaded for tests and are not part of the product or the repository.
