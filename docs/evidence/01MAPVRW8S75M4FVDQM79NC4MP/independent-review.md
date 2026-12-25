# Independent review of work 7 of version 3.0.0 (project memory)

By a separate agent (model Claude Opus 5.6) that did not take part in the
construction, on 2026-12-25. It read the contract, the approved sketch and the
whole diff, and reproduced with synthetic data, no network and no real key.

| Round | Commit | Verdict | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|---|
| 1 | 3c685b5 | Not ready | 0 | 2 | 8 | 7 |
| 2 | 6f212af | Not ready | 0 | 1 | 2 | 5 |
| 3 | 16b0d2b | Ready | 0 | 0 | 1 | 3 |

The changes after 16b0d2b were read by the security reviewer (its rounds 3 and
4), for correctness too.

What it found and was corrected:

- P1: the sentence shown as said was the model's copy, which could have another
  figure or the opposite. What is kept now is what the transcript says.
- P1: figures written in words were not checked. They are read now in Spanish
  and in English, on both sides (`meetingtool/memory/numbers.py`).
- P1 (round 2): that reader took "15 mil" for 15 and 1000.
- P2: a report corrected while its findings were looked for; an old page that
  wrote what it had not shown; a search that could never end when the good
  findings were already known; a reply cut in two turns, told as none; a
  question added by hand; a correction that gave no notice; the missing key,
  told only at the end; and hours, years and halves said in words.
- P3: all those of round 1, and those of the other rounds except the ones below.

What stays, on purpose:

- "Once" in English counts as 11 in what a transcript gives, since a meeting
  may mix languages; the page says that the quote does not have that figure.
- "At nineteen thirty" and "a las veinte treinta" are not read as hours: a true
  finding written "19:30" is left out and counted.
- The line of the report a finding is tied to may be another one when none
  says it with nearly the same words.

## What is commercial, kept apart

The owner asked for it on 2026-12-25, after those rounds: commit 75e2ddd and
the ones after it. A separate agent read the first; the security reviewer read
the corrections, for correctness too.

| Round | Commit | Verdict | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|---|
| 4 | 75e2ddd | Ready | 0 | 0 | 6 | 3 |

- Corrected: usual ways of saying a price that were not recognised; a price
  that comes with a corrected report, or a meeting that becomes commercial
  later; the titles of commercial meetings in the document; the topic on the
  contradictions page; texts that promised too much.
- Not corrected, on purpose: a meeting of the former type Discovery counts as
  consulting until a person says otherwise, as the manual says; and a finding
  of the work that says the same as a commercial one the project has is taken
  for the same.
- The whole suite was run on da9012e: two older tests failed and were settled
  (one by undoing a change, one by damaging the record after the payment), and
  the modules touched afterwards were run again. One test did not end:
  AR05AltasSimultaneas, of the INGOL kits, which the pull request does not run,
  takes more than 280 seconds also at d033433.

- What the owner asked afterwards, of prices said in consulting meetings, is in
  the security review (rounds 8 and 9), which looked at both.

Not checked by it: real models' answers, the pages in a browser, and the whole
test suite, which the pull request runs.
