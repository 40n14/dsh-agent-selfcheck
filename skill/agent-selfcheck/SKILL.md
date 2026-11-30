---
name: agent-selfcheck
description: Read-only self-check of an AI agent's own setup - instruction files (CLAUDE.md, AGENTS.md, GEMINI.md, rules), memory notes, skills, scheduled tasks and settings. Finds stale statements, expired temporary rules, broken file paths, files missing from their index, duplicates, contradictions, oversized always-loaded files and leftovers, then writes a report for the owner to decide on. Works for any agent that can run Python (Claude Code, Codex, Gemini CLI, DeepSeek Harness, Cursor, OpenCode) and for models reached only through an API, including small local ones. Use whenever the user asks to self-check, audit, review, tidy or clean up the agent's memory, skills, rules or config, asks what in the setup is outdated, wants a regular or monthly maintenance check, or says things like "自检", "检查一下你的记忆和技能", "哪些设置该更新了". Nothing is changed without the owner's approval, and fixes are made on copies that a person reviews.
---

# Agent self-check

An agent's setup goes bad quietly. Notes say "currently" about things that changed months ago, paths point at folders that were deleted, two files give different answers to the same question, and files that load in every session keep growing. This skill finds those things and puts them in front of the owner.

The work is split three ways:

- **The script** does everything that can be counted or looked up: which files exist, sizes, broken paths, index gaps, duplicates, dates.
- **You** do the judging a script cannot do. The skill was calibrated with DeepSeek flash 1017; a less capable model can be tested first with a short practice round, if the user wants that.
- **The owner** decides how deep to look and what gets fixed. The check itself changes nothing.

## The one command

Every step runs the same script, `scripts/selfcheck.py` in this skill's folder. You type the first command yourself:

```
py "<folder of this skill>/scripts/selfcheck.py" detect          (Windows)
python3 "<folder of this skill>/scripts/selfcheck.py" detect     (Linux, macOS)
```

If that launcher is missing, try `python`. On Windows a bare `python` is often an empty placeholder that prints nothing and does nothing; when a command returns no output at all, that is what happened, so switch to `py`. From then on the script prints the exact next command, ready to copy. You never need to build one yourself.

In the rest of these files, `SC` is short for that launcher plus the full path of the script. It is not a real command; when in doubt, copy the full command from the script's output.

By default, the script writes its own files under `~/.agent-selfcheck` (or `AGENT_SELFCHECK_HOME`). If the owner specifies `--out`, the run data and report go into a run folder there. `detect` prints the default state folder.

If non-English text in the script's output looks garbled, do not guess at it. Every step ends with the path of a UTF-8 copy of the same text (`current-step.md`); read that instead.

## Rules

Each of these is here because breaking it has caused real damage or a wrong report.

1. **Change nothing during the check.** Do not edit, move, rename or delete any file. The script writes its own files to the locations described above. A rename that looked harmless once broke two other programs that used the path.
2. **Never change a real file yourself, even when fixing.** Fixes are made on copies; a person reviews them and that person replaces the real files (see "Fixing" below). This holds for every model and even when you are asked to "just do it".
3. **Stay out of private places.** The script never opens names like `secrets`, `private`, `diary`, `.env`, `sessions`. Do not open them yourself either. If the user names more places to avoid, pass each one with `--exclude`.
4. **Numbers and paths come from the script.** Do not count or recall them yourself.
5. **Every problem you report needs a word-for-word quote** from the file. The script checks that the quote is really there and throws the finding out if it is not. (This is about problems you report yourself with `add`. For the dated lines the script shows you, it already holds the line; you only give the answer.)
6. **UNSURE is a good answer.** A wrong "this is outdated" costs the owner more than an honest "I cannot tell".
7. **Never print keys or passwords.** If you see one, report only the file and line.

## Steps

1. Run the `detect` command above. It lists the agent platforms found on this machine and prints the commands for the next steps. It only checks which folders exist and counts file names.
2. Decide about the practice round. It is **optional, and not done by default**: this skill was calibrated with DeepSeek flash 1017, and a model at least that capable (current cloud models from the major vendors are) is taken to pass. Running it anyway only spends the user's quota.
   - **You are at least that capable:** skip it and go to step 3. The report says that no practice round was taken.
   - **You are a small local model, or not sure:** tell the user, in one or two sentences, that the skill was calibrated with DeepSeek flash 1017, that you may judge less reliably, and that a practice round of about two minutes on sample files would show it. Let them choose. Only if they say yes, run the `probe` command that `detect` printed and follow the script until `grade` prints the result; during the round read only what the script shows you and the practice files it names, not this skill's `reference/` files. If they say no, go on; at most judge dated lines (`--depth lines`) and do not make fixes.
   - If `detect` lists a result for your own model name from the last 90 days, it is used automatically. A practice round has three results: **passed** (your judgments are used for everything), **passed, single lines only** (you judge dated lines only), **not passed** (the script's findings only, still a useful report).

   Give the model name you were told you are (the short name from your system prompt is fine) with `--model`; it is the label in the report and the name a practice result is stored under.
3. Decide how deep to look. This is the owner's choice, because it is a question of cost:

   | `--depth` | What is done | Cost |
   |---|---|---|
   | `facts` | the script's checks only | none |
   | `lines` (default) | plus: you judge the dated lines the script picks out | small |
   | `read` | plus: you read every file, compare across files, review settings and scheduled tasks | the scan prints it in tokens; it can be large |

   If the user did not say, use `lines`, and tell them what `read` would cost (the scan prints the number).
4. Start the check with the `scan --model` command that `detect` printed (or, after a practice round, the one `grade` printed). Add what the request needs:
   - `--depth facts|lines|read`
   - `--lang en` or `--lang zh` for the language of the report. The scan prints which one it uses; write your notes in that language, because they are copied into the report as you wrote them.
   - `--project "<folder>"` to include a project folder (its AGENTS.md, CLAUDE.md, rules and so on)
   - `--root "<folder>"` to include any folder of notes
   - `--only-root` together with `--root` or `--project` to check only those folders
   - `--exclude "<name>"` for each place the user wants left alone
   - `--changed-only` to read only files that are new or changed since the last check

   Then do what the script prints. It leads you one step at a time. `SC next` shows the current step again.
5. When the script says the steps are finished, run the `report` command it prints. It writes `report.md` and prints a short message for the user. Give the user that message and stop.

## Judging dated lines

The script shows lines that carry an old date and wording about the present. For each one, answer:

- **STALE** - it says how things are *now* or what is *about to happen*, and it was written long ago. It may no longer be true.
- **EXPIRED** - a temporary rule, a deadline or a reminder whose date has passed.
- **KEEP** - it records something that *happened*, or it is a rule or fact meant to last.
- **UNSURE** - you cannot tell from the lines shown.

| The line | Answer | Why |
|---|---|---|
| `As of 2025-04-01 we are waiting for the owner's reply about the logo.` | STALE | a present situation from long ago |
| `Until 2025-06-30, do not deploy on Fridays.` | EXPIRED | a temporary rule; the end date has passed |
| `2025-02-11: moved the notes folder to drive D.` | KEEP | records what happened |
| `Since 2025-01-05 always answer in Chinese.` | KEEP | a lasting rule; the date only says when it began |
| `2025-05-20: the build is now fixed.` | KEEP | a record of a past event, even though it says "now" |

Every line you are shown is old. The question is whether it claims something about the present or the future that has probably changed.

## Reading files (`--depth read`)

Read `reference/reading.md` before the first batch. It covers what to report, how to quote, keeping notes so that files far apart can be compared, the cross-file pass, settings and scheduled tasks, using subagents, and the advice section of the report.

## Fixing

Only after the user has read the report and approved specific items. Follow `reference/fixing.md`. In short:

- `SC fix take "<file>"` gives you a copy. Edit the copy, never the real file.
- `SC fix review` writes a before/after document. Give it to the user and tell them, every time, that replacing cannot be undone.
- The user runs `SC fix apply` themselves in an interactive terminal. It asks for confirmation three times. The script cannot tell whether a person or an AI is typing. As an AI, you must never run it, including with terminal tools.

A model that took the practice round and did not fully pass it, or a less capable model whose user chose to skip the round, does not make fixes at all.

## Models that cannot run commands

A small local model, or any model reached only through an API, does not have to drive the script. The script can drive the model. Someone (the user, or another agent) runs one command:

```
python "<folder of this skill>/scripts/selfcheck.py" run --api http://127.0.0.1:5001/v1 --model "<model name>"
```

`--api` is the base address of any OpenAI-style chat API (KoboldCpp, llama.cpp server, Ollama, LM Studio, a hosted API). The script scans, puts each dated line to the model as a one-word question, and writes the report. A model run this way judges dated lines at most. There is no practice round unless the user adds `--probe` (20 sample lines first; worth it for a model less capable than DeepSeek flash 1017, or when unsure). A practice result already stored for the same `--model` name in the last 90 days is used automatically.

The address must be on the same machine unless `--allow-remote` is given, because lines from the user's notes are sent to it. Do not add `--allow-remote` yourself; that is the user's decision. If the API needs a key, pass the *name* of the environment variable that holds it with `--api-key-env`, never the key itself.

With no model at all, `SC scan --depth facts` followed by `SC report` gives the script's findings alone.

## Running it regularly

Once a month is enough for most setups. Start each check with `scan --model "<name>"`; a practice result stored under that name is reused for 90 days. After a first full read, add `--changed-only`: the script still re-runs all of its own checks on everything and marks findings that were already open last time. To schedule it, use whatever your platform offers (a scheduled task, an automation, cron) with a prompt like: "Run the agent-selfcheck skill. Read-only. Show me the report."

## Files in this skill

- `reference/reading.md` - how to read files for problems (`--depth read`)
- `reference/not-a-problem.md` - things that look like problems and are not
- `reference/fixing.md` - how fixes are made: on copies, reviewed by a person, replaced only by that person
- `reference/profiles.md` - how to add a platform, folders, exclusions, thresholds
- `reference/calibration.md` - how the skill was calibrated with DeepSeek flash 1017, the optional practice round and its pass line, measured scores
- `scripts/selfcheck.py`, `scripts/profiles.json` - the script and its table of where each platform keeps its files
- `probe/` - the sample files of the practice round
