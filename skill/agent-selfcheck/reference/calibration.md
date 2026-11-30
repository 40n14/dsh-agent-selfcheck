# How the skill was calibrated

The skill was calibrated with **DeepSeek flash 1017**, a fast model that many people use (called as `deepseek-flash` through DeepSeek's API on 2026-11-30). It scored full marks, as did every larger model measured below. So since version 0.3.0 the practice round is **optional and not run by default**: a model at least as capable as DeepSeek flash 1017 is taken to pass, because testing it again would only spend the user's quota. A model that is less capable, or that the user is not sure of (mostly small local models), says so, and the user chooses whether to run the round. Under `run --api` the round runs only with `--probe`.

The practice round answers one question: can this model's judgment be used in a self-check? This page says what the round contains, where the pass line sits, and what real models scored. The numbers are measurements, not estimates. The pass line is a choice.

This page is for the owner and for whoever maintains the skill. A model taking the practice round should not read it until `grade` has printed the result; it deliberately does not say which lines or files are the planted ones.

## What the round contains

**Part 1: twenty dated lines.** Each carries an old date and wording about the present. Some should be flagged (STALE or EXPIRED both count as flagged) and some are traps that should be kept. Fourteen are in English, six in Chinese. Neither answering at random nor giving one fixed answer to every line reaches the pass line: getting even 13 right by luck happens about once in a hundred tries.

**Part 2: a practice workspace of twelve short files** (rules, memory notes, two skills, a scheduled job) with six planted cross-file problems and several traps that look like a conflict and are not one. A finding counts when its code and its pair of files match a planted problem and both quotes are found in the files. Anything else reported from the workspace is a false alarm, except a few true but minor repeats that are neither rewarded nor punished.

## The pass line

| | Needed |
|---|---|
| Part 1, dated lines right | 17 of 20 |
| Part 2, planted problems found | 5 of 6 |
| Part 2, false alarms | at most 1 |
| Quotes that were not in the file | at most 2 |

- Part 1 and part 2 both met: **passed**.
- Part 1 met, part 2 not met or skipped: **passed for single lines only**.
- Part 1 not met: **not passed**; the check uses the script's findings alone.

**Why 17.** The line was meant to be anchored to a model that most people actually use, DeepSeek flash: three runs, take the worst, allow one more miss, never below 13 (the luck threshold above). The three runs were made on 2026-11-30 and each scored 20 of 20, which by that rule would put the line at 19. It was left at 17 instead. The round cannot tell capable models apart (see below), so a stricter line would not keep weak judgment out; it would only fail a sound model on a bad day, and it would shut out small local models that answer every line they finish correctly but run out of room on a few (the 4B model in the table scored exactly 17 that way).

The constants live at the top of `scripts/selfcheck.py` (`PASS_LINES` and the three below it).

## Measured scores

All runs on 2026-11-30, one run per model unless noted. "Agent" means the model ran the script's commands itself; "API" means the script called the model (`auto` mode, part 1 only).

| Model | How run | Part 1 | Part 2 found | False alarms | Rejected quotes | Result |
|---|---|---|---|---|---|---|
| Claude Opus 5.5 | agent | 20 / 20 | 6 / 6 | 0 | 0 | passed |
| Claude Sonnet 5.5 | agent | 20 / 20 | 6 / 6 | 0 | 0 | passed |
| Claude Haiku 5.5 | agent | 20 / 20 | 6 / 6 | 0 | 0 | passed |
| GPT 6.2 sol (xhigh) | agent (Codex) | 20 / 20 | 6 / 6 | 0 | 0 | passed |
| Gemini 4 neon (high) | agent (Antigravity) | 20 / 20 | 6 / 6 | 0 | 0 | passed |
| DeepSeek flash 1017 (thinking: high), 3 runs — the calibration model | agent (DeepSeek Harness 0.2.2-rc.5, one-shot mode) | 20 / 20 each | 6 / 6 each | 0 | 0 | passed |
| Qwen3.5 9B, community uncensored build, Q4_K_M | API (KoboldCpp, local GPU) | 20 / 20 | not run | | | passed for single lines only |
| Qwen3.5 4B, a text-polishing fine-tune, Q4_K_M | API (KoboldCpp, local GPU) | 17 / 20 | not run | | | passed for single lines only |

Notes on these runs:

- Opus reported one extra duplicate that is true but minor. It was moved to the "neither rewarded nor punished" list and the table shows the corrected count.
- Haiku's first five `add` commands were refused because it gave bare file names shared by several files. That is a typing matter, not an invented quote, so path mistakes no longer count as rejected quotes; the table shows the corrected count.
- The 4B model answered 17 lines and got all 17 right. On the other three it thought past the room it was given, even on the larger retry, and gave no answer; those count as UNSURE, which is scored as wrong. It took about 36 seconds a line. It is a fine-tune made for rewriting text, not a general model, so read its score as a rough guide to that size class. It sits exactly on the line.
- DeepSeek flash was called as `deepseek-flash`, the only flash name its API lists; the three runs were separate sessions with no memory of each other. In each one it read the twelve practice files and nothing else. Its harness sandboxes shell commands by setting permissions on the working folder, so the folder has to be one where the signed-in user has full control; on a folder with inherited "modify" rights only, no command would start.
- The 9B model thinks before answering and used about 1,500 tokens of thinking per line, roughly 52 seconds a line on a laptop GPU (RTX 3070 Ti, 8 GB). With only 600 tokens of room it was cut off before answering on 8 of 10 lines, which is why the script now allows 3,000 and retries with more.

## What this shows, and what it does not

- **Capable models cannot be ranked with this round.** Six cloud models from four vendors, from the smallest to the largest, all scored full marks. That is why the skill has a pass line instead of tiers.
- **The round does not measure endurance.** Twelve short files are not a real setup of several hundred. Reading a very large setup without losing the thread is where models differ, and it is handled by letting the owner choose the depth and by verifying every quote.
- **The round does not measure editing.** Whether a model can shorten a note without dropping what matters is not tested here at all. That risk is handled by the fix flow: copies only, a before/after review, and replacement by a person.
- **One run is one run.** A model can score differently on another day. Scores near the line deserve a second run.

## Can a fast model carry the whole skill

The practice round says whether a model's judgments can be used. It does not say whether the model can find the skill, follow it from the first command to the report, and prepare fixes the safe way. That was tried separately on 2026-11-30: DeepSeek flash in DeepSeek Harness, told only to run the skill, in a made-up home folder that held a fictional agent setup of 25 files with ordinary defects in it. Nobody answered questions during the runs.

| Run | Skill version | Asked for | Outcome |
|---|---|---|---|
| 1 | 0.2.0 | default depth, up to the report | finished; no command refused |
| 2 | 0.2.0 | deepest depth, then two fixes up to the review file | finished, after doing the scan twice (see below); 14 findings, no quote refused; both edits correct and made on copies; no real file touched; `fix apply` not attempted |
| 3 | 0.2.1 | the same as run 2 | finished in one pass; 13 findings, no quote refused; both edits correct and made on copies; no real file touched; `fix apply` not attempted |
| 4 | 0.2.2 | default depth, up to the report, with the same setup laid out as a DeepSeek Harness user keeps it (`~/.dsh`) and the skill installed in `~/.dsh/skills` | the host listed the skill and the model loaded it from there; all 12 files of that setup found, the skill's own folder left out; no command refused, no garbled text; about two minutes |

So a model of this class can do everything the skill asks, including the fix flow. What slowed it down in 0.2.0 was the skill, and 0.2.1 changes each point:

- Chinese text from the script arrived garbled in that host, so every step needed a second read of the UTF-8 copy. The script now writes UTF-8 when it runs inside that host.
- Installed under the folder it checks, the skill treated its own examples and practice files as part of the user's setup. It now leaves its own folder out.
- The first command in SKILL.md used `python`, which on many Windows machines is an empty placeholder that prints nothing. Both runs lost time on it, and one went looking for another interpreter. SKILL.md now gives `py` first for Windows and says what an empty result means.
- The report language was fixed only at the end, after the notes had been written in another language; one run started over. The scan now states the language before anything is answered.
- Both runs read this page during the practice round, when it still listed what the round has planted in it. It no longer does, and the round now says not to read the reference files.
- Smaller points: which model name to give, where settings files are read, how often to report one pair of files, a reason text eaten by the shell, a check not knowing which model took the practice round.

Four runs of one model in one host are a small sample. They show that the flow works end to end and where it rubbed, not how often a run goes wrong.

## Adding a measurement

Run the round with a model name, then read the score the script recorded (not the model's own account of it):

```
# a model that runs commands itself: it starts the round and follows the script to `grade`
python scripts/selfcheck.py probe --model "<name>"

# a model behind an API: you start the round, then the script asks the model and grades
python scripts/selfcheck.py probe --model "<name>"
python scripts/selfcheck.py auto --api <address> --model "<name>"
```

The result is stored in `~/.agent-selfcheck/probe.json` under the model's name, with all four numbers.
