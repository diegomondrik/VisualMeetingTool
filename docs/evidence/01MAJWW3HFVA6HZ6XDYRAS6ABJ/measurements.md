# Measurements of work 2 (2026-12-23)

Two real meetings of the owner, which stay outside this repository: one of
requirements in Spanish (97 frames) and one of presales in English (150
frames). The judges did not know who wrote each text.

## Who writes the summary

Two summaries by each model for each meeting. In both meetings the two by
GPT-6.1 Sol were placed above the two by GPT-6.2 Sol, by a small gap (two
judges of different companies in the first, one in the second). 6.1 stays the
default.

## Who reads the frames

| | Requirements, 12 frames | Presales, 12 frames |
|---|---|---|
| Google, 35 per request and a rule against pointing | best in 5, no wrong figure | best in 0, 1 wrong figure |
| ChatGPT (GPT-6.2 Sol) | best in 7, some miscopied figures | best in 12, no wrong figure |

Frames, of 70 of the second meeting, whose reading points to another frame in
place of its figures: 40 as version 2.0.0 reads them, 13 with 35 per request
and the rule, 0 after those 13 are read again.

A cheaper model of Google (gemini-3.5-flash-lite) was discarded: about 80
wrong values in 12 frames.

## Cost and quota

- Google, 70 frames: US$0.21, and US$0.06 to read again the 13. For 150
  frames that is about US$0.59 (an extrapolation), double from 2027-01-01.
- ChatGPT: 35 frames took 240 s in one meeting and 458 to 558 s in the other;
  97 frames used about 8 points of the plan's 5-hour quota, a summary about 2.

## What Codex lets the model do

Codex 0.166, asked to list its tools with a made-up request. As it comes: some
250, commands and the person's ChatGPT applications among them. With the
options this change uses: none that reads a file, runs a command or reaches
the network or the account; a command it tried was refused. After the
reviews, everything that Codex lists is turned off, on or not, except the two features
that hold the session and a company's proxy.

## Whole runs with the real Codex

The application, a made-up video and a made-up transcript, run again after
the corrections of the reviews (2026-12-23):

| Way | Format | Result | Paid |
|---|---|---|---|
| ChatGPT only | summary | done | US$0 |
| ChatGPT only | register | done | US$0 |
| Google + ChatGPT | summary | done | US$0.0122 |

Not tested: a long real meeting through the application with ChatGPT only, a
real quota running out (its message was reproduced by the fake Codex), and
GPT-6.2 Sol or Claude 5.6 with a key.
