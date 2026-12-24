# Security review of work 5 of version 3.0.0 (AI models)

By a separate agent (model Claude Opus 5.6) that did not take part in the
construction, on 2026-12-24, with synthetic data, no network and no real key.

| Round | Commit | Verdict | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|---|
| 1 | 52b8f40 | Not ready | 0 | 1 | 3 | 5 |
| 2 | 5c924f1 | Ready, with limits | 0 | 0 | 3 | 3 |
| 3 | 6b27f82 | Ready | 0 | 0 | 0 | 2 |

What it found and was corrected:

- A search wrote over a model saved meanwhile.
- A way of paying or a model that left the list sent the meetings to another
  company without asking. The application now stops and asks.
- A fetched price of almost nothing turned the caps off.
- A run could stay active for ever if its model left the list as it started.
- A malformed list or record, a model listed under another company, a
  comparison with no real limit, and the ChatGPT training check it skipped.

What stays, on purpose:

- A new version of the application can recommend another company to a person
  who never chose a model and has several keys. docs/MAINTAINING.md asks to say
  it in the release notes; this version's list does not do it.
- The price of a model new to the list is checked by hand.

Checked without findings: each key goes only to its provider's fixed address,
no redirect is followed, the list is fetched without a key, the subscription
does not fall to a paid key, the pages escape what they show, and nothing of a
real meeting is in the change.
