# agent-selfcheck

A read-only self-check for an AI agent's own setup: instruction files, memory notes, skills, scheduled tasks and settings. It works with any agent that can run Python, and with models reached only through an API, including small local ones.

[中文说明](README.zh-CN.md)

## Why

An agent's setup goes bad quietly. Notes say "currently" about things that changed months ago. Paths point at folders that were deleted. Two files answer the same question differently. Files loaded in every session keep growing. Nobody notices until the agent acts on something that stopped being true.

## How it works

The job is split three ways.

- **A script** (Python, standard library only) does everything that can be counted or looked up: which files exist, sizes, broken paths, index gaps, exact duplicates, skill headers, dated lines, what changed since the last check.
- **The model** does the judging a script cannot do.
- **You** decide how deep to look and what gets fixed. The check changes nothing.

### Calibrated with DeepSeek flash 1017; the practice round is optional

We started with three tiers for small, medium and large models. Then we measured, and six cloud models from four vendors, DeepSeek flash 1017 included, all got full marks on the practice round (see [reference/calibration.md](reference/calibration.md)). Ranking capable models against each other on this task tells you nothing, and testing them every time only spends your quota. So the skill was calibrated with DeepSeek flash 1017, and **a model at least that capable is not tested at all**. A model that is less capable, or that you are not sure of (small local models, mostly), says so and lets you choose whether to run the practice round first. It gives one of three results:

| Result | What the model does in the check |
|---|---|
| **passed** | everything, to the depth you choose |
| **passed, single lines only** | judges dated lines; does not read whole files for problems |
| **not passed** | nothing; the report has the script's findings alone |

The practice round is 20 dated lines to judge (some of them traps that look outdated and are not) and a small workspace of 12 files with planted cross-file problems and traps. Missing a problem and reporting a trap both count against the model. Blind guessing does not reach the pass line.

### You choose the depth

How much a check costs depends on how much is read, and that is your call, not a property of the model.

| `--depth` | What is done | Cost |
|---|---|---|
| `facts` | the script's checks only | none |
| `lines` (default) | plus: the model judges the dated lines the script picks out | small |
| `read` | plus: the model reads every file, compares across files, reviews settings and scheduled tasks | printed in tokens before it starts; can be large |

### What keeps a weak model from doing harm

- **The script leads.** At each step it prints one task and the exact command to run next.
- **Every finding needs a word-for-word quote.** The script checks the quote against the file and throws the finding out if it is not there. Invented findings do not reach the report.
- **Counts and paths come from the script,** not from the model.
- **The report says what was not checked,** so a narrow check is not mistaken for a clean bill of health.
- **Nothing is changed** during a check.

### Fixing without losing data

Tidying is where data gets lost: an agent shortens a note and drops the one line that mattered. So no model, however capable, changes a real file.

1. The agent takes a copy (`fix take`) and edits only the copy. The script keeps a second, untouched copy of the original.
2. `fix review` writes a before/after document with each change and its reason. It flags files over 300 bytes that shrank to under a third and marks conflicts where someone else changed the real file. If a file is too large to show the comparison, the review gives only the two paths for direct comparison.
3. You replace the real files yourself with `fix apply` in an interactive terminal. It warns three times that **replacing cannot be undone** and asks for a typed confirmation each time. The script cannot tell whether a person or an AI is typing. AI agents must never run it, including with terminal tools.

The originals stay in the fix folder until you delete them. Treat a replacement as final anyway: once a file changes, every agent on the machine starts acting on the new text.

### Models that cannot run commands

Driving a script step by step takes reliable tool calling, which is where small local models fail first. So the direction can be reversed: the script calls the model. (For small local models there is also a basic edition, [agent-selfcheck-basic](https://github.com/40n14/agent-selfcheck-basic): the same script with instructions of about 3 KB instead of 11 KB, stopping at judging dated lines.)

```
python scripts/selfcheck.py run --api http://127.0.0.1:5001/v1 --model my-local-model
```

`--api` is the base address of any OpenAI-style chat API (KoboldCpp, llama.cpp server, Ollama, LM Studio, a hosted API). The script scans, puts each dated line to the model as a one-word question, and writes the report; add `--probe` to run the practice round first. No agent framework is needed. A model run this way judges dated lines at most. The address must be on the same machine unless you add `--allow-remote`, because lines from your notes are sent to it.

Models that think before answering need room: the default allows 3000 tokens per answer and retries with more when a reply is cut off. A 9B model on a laptop GPU took about a minute per line.

## Install

Clone or copy this repository into your agent's skills directory, for example `git clone https://github.com/40n14/agent-selfcheck ~/.claude/skills/agent-selfcheck`. Skills directories by agent:

- Claude Code: `~/.claude/skills/agent-selfcheck/`
- Codex: `~/.codex/skills/agent-selfcheck/`
- DeepSeek Harness: `~/.dsh/skills/agent-selfcheck/` (or `~/.agents/skills/agent-selfcheck/`, which it also reads), or install it as a plugin: [dsh-agent-selfcheck](https://github.com/40n14/dsh-agent-selfcheck)
- other agents that read `SKILL.md` skills: their skills folder

The check covers every agent it finds on the machine, not only the one running it. What that agent reads goes to its own model provider, so if you use several agents, run the check in the one you trust with all of their files, or limit it with `--platform`.

For an agent without skill support, put the folder anywhere and tell it: "Read `<path>/agent-selfcheck/SKILL.md` and follow it."

Requires Python 3.8 or newer. No packages to install.

## Use

Ask your agent: "Run a self-check of your setup." Or drive it yourself:

```
python scripts/selfcheck.py detect
python scripts/selfcheck.py scan --model "<model name>"
python scripts/selfcheck.py next
python scripts/selfcheck.py report
```

`scan` starts the check and `next` shows the current step whenever you need it again; when the check is done, `report` writes `report.md`. To test a model first (optional), run `probe --model "<model name>"` before `scan`, have the model answer the practice questions, run `grade`, and start the scan with the command it prints.

To get only the script's findings, with no model involved:

```
python scripts/selfcheck.py scan --depth facts
python scripts/selfcheck.py report
```

Useful options for `scan`: `--depth`, `--project <folder>`, `--root <folder>`, `--only-root`, `--platform <key>`, `--exclude <name>`, `--changed-only`, `--lang en|zh`. See [reference/profiles.md](reference/profiles.md).

## What it checks

| Found by the script | Judged by the model |
|---|---|
| paths in the text that do not exist | statements about the present that are probably outdated |
| index links to missing files; files missing from their index | temporary rules and deadlines that have passed |
| large files; total weight of what loads every session | two places that disagree, or say the same thing |
| identical files; skills with the same name | files that are mostly history and could be far shorter |
| broken skill headers; settings that do not parse | instructions that cannot be followed as written |
| whole-tool permissions; text that looks like a key or password | content in the wrong place; risky instructions |
| backups and leftovers; largest folders; changes since last time | |

## Privacy

Everything runs locally. The script reads only the files listed in `scripts/profiles.json` plus folders you add, never opens names such as `secrets`, `private`, `diary`, `.env` or `sessions`, and writes check output only under `~/.agent-selfcheck` or the folder you specify with `--out`. Lines that look like keys or passwords are reported by file and line number, never shown. What the model does with the text it reads is governed by your agent, as with any other task. In `run --api` mode, lines from your notes go to the address you give; the script refuses addresses outside your machine unless you allow them.

## Limits

- The table of where each platform keeps its files is a best effort and will drift as platforms change. A wrong entry matches nothing and does no harm; fixing one is a small edit to `profiles.json`.
- Path checking works on prose, which is messy. Expect a few false alarms (paths with spaces, paths on other machines) and treat that section as a list to glance through.
- The practice round is small. It tells "cannot be relied on" from "can", nothing finer, and a model can score differently on different days.
- The practice round does not measure the two things that separate models in real use: reading a very large setup without losing the thread, and rewriting a note without dropping what matters. The first is handled by letting you choose the depth; the second by the copy-and-review rule for fixes.
- Dated-line detection depends on the notes having dates. Undated stale statements are found only at `--depth read`.
- Tested on Windows. Reports from other platforms are welcome.

## License

MIT. See [LICENSE](LICENSE).
