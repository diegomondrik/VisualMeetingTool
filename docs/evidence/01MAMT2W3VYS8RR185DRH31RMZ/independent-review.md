# Independent review of work 5 of version 3.0.0 (AI models)

By a separate agent (model Claude Opus 5.6) that did not take part in the
construction, on 2026-12-24. It read the contract, the approved sketch and the
whole diff, and reproduced with synthetic data, no network and no real key.

| Round | Commit | Verdict | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|---|
| 1 | 52b8f40 | Not ready | 0 | 1 | 5 | 3 |
| 2 | 5c924f1 | Not ready | 0 | 1 | 0 | 2 |
| 3 | 6b27f82 | Ready | 0 | 0 | 0 | 1 |

What it found and was corrected:

- P1: a reading of the frames kept by an earlier version was paid again.
- P1: going back to the recommended models blocked other ways of paying.
- P2: that same button lost the choice of an earlier version; a search wrote
  over what was chosen meanwhile; a model taken out of the list was replaced
  without a word; the comparison accepted an OpenAI key for what it cannot do,
  and judged the registers without the screens.
- P3: folders made before the repository check, news lost between two lists, a
  docstring, and what stays if the disk fails between two writes. The last one
  was corrected after round 3 with its test, and not reviewed again.

Not checked by it: the providers' real answers, the whole test suite (the pull
request runs it), the pages in a browser, and the tokens an image really takes
with Claude, to be measured before "Claude only" is offered.
