# Security review of work 7 of version 3.0.0 (project memory)

By a separate agent (model Claude Opus 5.6) that did not take part in the
construction, on 2026-12-25, with synthetic data, no network and no real key.

| Round | Commit | Verdict | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|---|
| 1 | 3c685b5 | Not ready | 0 | 1 | 3 | 5 |
| 2 | 6f212af | Ready | 0 | 0 | 2 | 3 |
| 3 | d967f4b | Not ready | 0 | 1 | 0 | 2 |
| 4 | f10b67a | Ready | 0 | 0 | 0 | 2 |

What it found and was corrected:

- P1: the requirements document without what is commercial could print a
  commercial datum in the question of a contradiction.
- P1 (round 3): "½ millón" or a loose accent mark stopped the search after it
  was paid. They are read, and everything an answer is checked against is
  prepared before the request.
- An old page that wrote a value it had not shown; long quotes and many dates
  that took minutes; a speaker's name with a character Word cannot hold; an
  amount stuck to its currency that nobody checked.
- A meeting that is not there counted as consulting; damaged records that
  stopped a page; an identifier shown without escaping; the company that looks
  for findings, now named in the form and compared when it is sent; and the
  reason written for "both hold", which goes to the AI, now said there.
- The two of round 4 (a very long run of digits, and a fraction after a year)
  were corrected afterwards with their tests, and not reviewed again.

Checked without findings: every new address goes through the same checks as the
others, paths, what the pages escape, the confirmation about training, the caps
and the person's name, which is not sent to the AI.

What stays, by design:

- Findings nobody reviewed yet go in later searches of the project, as material
  and not as instructions.
- What is confirmed from commercial meetings is read by the project's next
  reports; the class of a meeting only filters the requirements document.
- Only figures, dates, times and addresses are checked against the meeting; the
  rest is for the person who reviews.

Not checked by it: a real model misled on purpose, a real browser, and real
project data.
