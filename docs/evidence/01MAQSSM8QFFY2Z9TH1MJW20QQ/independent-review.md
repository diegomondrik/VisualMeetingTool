# Independent review of work 8 of version 3.0.0 (manual and installer)

By a separate agent (model Claude Opus 5.6) that did not take part in the
construction, on 2026-12-25. It read the contract, the whole manual against the
code, the README, the maintenance notes and the packaging recipe, and probed
with synthetic data, no network and no real key.

| Round | Tree | Verdict | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|---|
| 1 | first version, not committed | Not ready | 0 | 1 | 6 | 16 |
| 2 | corrected, not committed | Ready | 0 | 0 | 0 | 5 |

What it found and was corrected:

- P1: the manual said that nothing else is sent, while the project's name, its
  client, the meeting's date and the name of who took the notes are sent too.
- P2: Claude 5.5 becoming 5.6 on an update; two Saves missing in the ChatGPT
  steps; what a copy of the data folder does not hold; which figures of a
  report are checked and which are not; a README that described an earlier
  product; and the reproduction of the limitation WI28-P3-1, which crashed.
- P3: those of round 1, except the one below, and the five of round 2. The
  wording that corrects those five was not reviewed again.

What stays, on purpose:

- `check_guide.py`, a script kept as evidence of an earlier work item, does not
  find `documents/`, `reviews/` and `versions/`: they are folders the program
  makes when it runs.

The installer was not built when this review was made: its output is in
`installer-build.txt`.
