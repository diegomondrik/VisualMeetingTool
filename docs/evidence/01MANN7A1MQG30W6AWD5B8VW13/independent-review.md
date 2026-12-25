# Independent review of work 6 of version 3.0.0 (looking again and correcting)

By a separate agent (model Claude Opus 5.6) that did not take part in the
construction, on 2026-12-25. It read the contract, the approved sketch and the
whole diff, and reproduced with synthetic data, no network and no real key.

| Round | Commit | Verdict | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|---|
| 1 | 790f396 | Not ready | 0 | 4 | 9 | 3 |
| 2 | b0b6c01 | No P0 or P1 open | 0 | 0 | 2 | 7 |
| 3 | 840ebaf | Ready | 0 | 0 | 0 | 1 |

What it found and was corrected:

- P1: a saving cut half way left the new Word with the old text, and the next
  one lost the original Word; and the tests of that could not fail.
- P1: a correction in a question register did not reach the project.
- P1: "Said before" could name the wrong person or a datum nobody said. It now
  shows the words themselves, checked in that person's turns.
- P2: a change applied to another line with the same words; a nested line that
  lost its place; the cost shown for one try only; one bad answer that stopped
  the other automatic reviews; what a failed review cost, not shown; a year
  nobody gave; recordings with few frames; an emptied section the project still
  remembered; a change accepted twice after a failure; a file in use while a
  saving was undone; and an alert still listed after being accepted.
- P3: all of them. The one of round 3 (an address at the end of a sentence) was
  corrected afterwards with its test, and not reviewed again.

What stays, on purpose: a number written in Spanish words is not checked
(docs/MAINTAINING.md says it).

Not checked by it: real models' answers, real meetings, Word holding the file
open, the pages in a browser, and the whole test suite, which the pull request
runs.
