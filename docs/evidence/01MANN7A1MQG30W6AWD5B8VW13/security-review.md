# Security review of work 6 of version 3.0.0 (looking again and correcting)

By a separate agent (model Claude Opus 5.6) that did not take part in the
construction, on 2026-12-25, with synthetic data, no network and no real key.

| Round | Commit | Verdict | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|---|
| 1 | 790f396 | Not ready | 0 | 1 | 6 | 5 |
| 2 | b0b6c01 | Ready | 0 | 0 | 0 | 6 |
| 3 | 840ebaf | Ready | 0 | 0 | 1 | 1 |

What it found and was corrected:

- P1: with Google and ChatGPT together, the automatic reviews of a register
  sent screens to ChatGPT without the confirmation about training.
- A run's record that could not be read counted as permission to send images.
- Line ends that brought a heading into a section, characters that lost a paid
  answer, and invisible ones that joined two figures into another.
- What only the model says it read on a screen is now named, with a warning.
- What the automatic mode sends, and to whom, is said in Settings and in the
  manual; and a request is refused if who looks or its cost changed since shown.
- Expressions that took too long, a transcript read outside its meeting's
  folder, an image added by hand taken for the meeting's, a saving undone that
  could delete what it could not give back, and a run that never ended.
- The two of round 3 (another slow expression, and a line of a report that
  begins with "Unseen:") were corrected afterwards with their tests, and not
  reviewed again.

Checked without findings: every new address goes through the same checks as the
others, a page that is opened sends and pays nothing, the pages escape what
they show, every paid try goes through the caps, and no key is in a log, an
error or an address.

Not checked by it: real attempts to mislead a real model, damaged or very large
videos, and two operations at once under load.
