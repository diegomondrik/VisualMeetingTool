# Security review of work 8 of version 3.0.0

By the same separate agent as the independent review, on 2026-12-25.

| Round | Verdict | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|
| 1 | Not ready | 0 | 1 | 0 | 0 |
| 2 | Ready | 0 | 0 | 0 | 1 |

- P1, corrected: the manual's Privacy section left out project data that is
  sent to the AI companies (see `independent-review.md`). A test now fails if
  it stops naming them.
- P3, corrected: the second request of the question register was not described.
- The change adds no route, dependency, permission or executable logic besides
  the version number and the text of two notices. No key and no client or
  meeting data was found in it.
- `meetingtool/reading/credentials.py` was not opened: it did not change, and
  the owner's settings keep it closed. What the manual says of the keys was
  judged from its callers and texts.
