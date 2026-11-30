# agent-selfcheck

A read-only self-check for an AI agent's own configuration: instruction files, memory notes, skills, scheduled tasks, and settings. It works with any agent capable of running Python, and with models accessible only through an API, including small local ones.

[中文说明](README.zh-CN.md)

## Motivation

An agent's configuration degrades silently. Notes describe the present state of things that changed months ago. Paths reference folders that no longer exist. Two files provide contradictory answers to the same question. Files loaded at every session grow without bound. These issues go unnoticed until the agent acts on information that is no longer accurate.

## How It Works

The work is divided among three parties.

- **The script** (Python, standard library only) handles everything that can be counted or looked up: file inventory, sizes, broken paths, index gaps, exact duplicates, skill headers, dated lines, and changes since the last check.
- **The model** performs the judgment that a script cannot.
- **The operator** decides the depth of inspection and what to fix. The check itself modifies nothing.

### Calibrated with DeepSeek flash 1017; the practice round is optional

The project initially defined three tiers for small, medium, and large models. Measurement showed that six cloud models from four vendors, DeepSeek flash 1017 among them, all achieved full marks on the practice round (see [reference/calibration.md](reference/calibration.md)). Ranking capable models against each other on this task yields no useful distinction, and testing them every time only consumes quota. The skill was therefore calibrated with DeepSeek flash 1017, and **a model at least that capable is not tested at all**. A model that is less capable, or whose capability is uncertain (primarily small local models), is identified as such; the operator may then choose whether to run the practice round first. It produces one of three results:

| Result | What the model does in the check |
|---|---|
| **passed** | everything, to the depth chosen |
| **passed, single lines only** | judges dated lines; does not read whole files for problems |
| **not passed** | nothing; the report contains the script's findings alone |

The practice round consists of 20 dated lines to judge (some of which are traps that appear outdated but are not) and a small workspace of 12 files with planted cross-file problems and traps. Missing a problem and reporting a trap both count against the model. Blind guessing does not reach the pass line.

### Depth selection

The cost of a check depends on how much text is read. This is controlled by the operator, not determined by the model.

| `--depth` | What is done | Cost |
|---|---|---|
| `facts` | the script's checks only | none |
| `lines` (default) | plus: the model judges the dated lines the script picks out | small |
| `read` | plus: the model reads every file, compares across files, reviews settings and scheduled tasks | printed in tokens before it starts; can be large |

### Safeguards against unreliable models

- **The script leads.** At each step it prints one task and the exact command to run next.
- **Every finding requires a word-for-word quote.** The script verifies the quote against the file and discards any finding whose quote is not present. Fabricated findings do not reach the report.
- **Counts and paths come from the script,** not from the model.
- **The report states what was not checked,** so that a narrow check is not mistaken for a clean bill of health.
- **Nothing is changed** during a check.

### Fixing without losing data

Data loss occurs during tidying: an agent shortens a note and drops the one line that mattered. For this reason, no model, regardless of capability, modifies a real file directly.

1. The agent takes a copy (`fix take`) and edits only the copy. The script retains a second, untouched copy of the original.
2. `fix review` produces a before/after document listing each change and its reason. It flags files over 300 bytes that shrank to under a third and marks conflicts where someone else changed the real file. If a file is too large to show the comparison, the review provides only the two paths for direct comparison.
3. The operator replaces the real files with `fix apply` in an interactive terminal. It warns three times that **replacing cannot be undone** and requires a typed confirmation each time. The script cannot distinguish whether a person or an AI is typing. AI agents must never run it, including with terminal tools.

The originals remain in the fix folder until manually deleted. Treat a replacement as final regardless: once a file changes, every agent on the machine begins acting on the new text.

### Models that cannot run commands

Driving a script step by step requires reliable tool calling, which is where small local models fail first. The direction can therefore be reversed: the script calls the model. (For small local models there is also a basic edition, [agent-selfcheck-basic](https://github.com/40n14/agent-selfcheck-basic): the same script with instructions of about 3 KB instead of 11 KB, stopping at judging dated lines.)

```
python scripts/selfcheck.py run --api http://127.0.0.1:5001/v1 --model my-local-model
```

`--api` accepts the base address of any OpenAI-compatible chat API (KoboldCpp, llama.cpp server, Ollama, LM Studio, or a hosted API). The script scans, submits each dated line to the model as a one-word question, and writes the report; add `--probe` to run the practice round first. No agent framework is required. A model run this way judges dated lines at most. The address must be on the same machine unless `--allow-remote` is specified, because lines from the agent's notes are sent to it.

Models that think before answering need room: the default allows 3000 tokens per answer and retries with more when a reply is cut off. A 9B model on a laptop GPU took about 52 seconds per line.

## Installation

Clone or copy this repository into the agent's skills directory, for example `git clone https://github.com/40n14/agent-selfcheck ~/.claude/skills/agent-selfcheck`. Skills directories by agent:

- Claude Code: `~/.claude/skills/agent-selfcheck/`
- Codex: `~/.codex/skills/agent-selfcheck/`
- DeepSeek Harness: `~/.dsh/skills/agent-selfcheck/` (or `~/.agents/skills/agent-selfcheck/`, which it also reads), or install it as a plugin: [dsh-agent-selfcheck](https://github.com/40n14/dsh-agent-selfcheck)
- other agents that read `SKILL.md` skills: their skills folder

The check covers every agent found on the machine, not only the one running it. Content read by that agent is sent to its own model provider. When using multiple agents, either run the check from the one trusted with all agents' files, or limit scope with `--platform`.

For an agent without skill support, place the folder anywhere and instruct it: "Read `<path>/agent-selfcheck/SKILL.md` and follow it."

Requires Python 3.8 or newer. No additional packages are needed.

## Usage

Instruct the agent: "Run a self-check of your setup." Alternatively, run the commands directly:

```
python scripts/selfcheck.py detect
python scripts/selfcheck.py scan --model "<model name>"
python scripts/selfcheck.py next
python scripts/selfcheck.py report
```

`scan` starts the check and `next` displays the current step when needed again; when the check is done, `report` writes `report.md`. To test a model first (optional), run `probe --model "<model name>"` before `scan`, have the model answer the practice questions, run `grade`, and start the scan with the command it prints.

To obtain only the script's findings, with no model involved:

```
python scripts/selfcheck.py scan --depth facts
python scripts/selfcheck.py report
```

Useful options for `scan`: `--depth`, `--project <folder>`, `--root <folder>`, `--only-root`, `--platform <key>`, `--exclude <name>`, `--changed-only`, `--lang en|zh`. See [reference/profiles.md](reference/profiles.md).

## What It Checks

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

Everything runs locally. The script reads only the files listed in `scripts/profiles.json` plus folders added by the operator, never opens names such as `secrets`, `private`, `diary`, `.env` or `sessions`, and writes check output only under `~/.agent-selfcheck` or the folder specified with `--out`. Lines that look like keys or passwords are reported by file and line number, never shown. What the model does with the text it reads is governed by the agent's own policies, as with any other task. In `run --api` mode, lines from notes are sent to the specified address; the script refuses addresses outside the local machine unless explicitly permitted.

## Limitations

- The table of where each platform keeps its files is maintained on a best-effort basis and will drift as platforms change. An incorrect entry matches nothing and causes no harm; correcting one is a small edit to `profiles.json`.
- Path checking operates on prose, which is inherently imprecise. A small number of false positives (paths with spaces, paths on other machines) is expected; treat that section as a list to review briefly.
- The practice round is small. It distinguishes "cannot be relied on" from "can", nothing finer, and a model may score differently on different days.
- The practice round does not measure the two factors that most differentiate models in real use: reading a very large configuration without losing coherence, and rewriting a note without dropping essential content. The first is addressed by allowing the operator to choose the depth; the second by the copy-and-review rule for fixes.
- Dated-line detection depends on the notes containing dates. Undated stale statements are found only at `--depth read`.
- Tested on Windows. Reports from other platforms are welcome.

## License

MIT. See [LICENSE](LICENSE).
