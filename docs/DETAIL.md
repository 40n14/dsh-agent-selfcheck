# Agent self-check

Agent setups go bad quietly: notes say "currently" about things that changed months ago, paths point at deleted folders, two files give different answers, and files loaded in every session keep growing. This plugin adds the **agent-selfcheck** skill, which finds those things and puts them in front of you.

## How to use

Start a session and say "run a self-check" (or 自检). The model:

1. lists the AI agents found on this computer;
2. scans the setup at the depth you choose: the script's checks only, plus judging old dated lines (default), or reading every file;
3. writes a report and stops.

The skill was calibrated with DeepSeek flash 1017, so DeepSeek flash and stronger models start right away, without a test. A weaker model, or one it is not sure of, asks you first whether to run a two-minute practice round on sample files.

## What it checks

DeepSeek Harness (`~/.dsh/AGENTS.md`, skills, profile patches, scheduled tasks), Claude Code, Codex, Gemini CLI, Cursor, OpenCode, Windsurf and the shared `~/.agents` folder, plus project folders you name.

## Safety

- The check changes nothing. The script writes only its own notes under `~/.agent-selfcheck`.
- Names such as `secrets`, `private`, `diary`, `.env`, `credentials` and `sessions` are never opened.
- Fixes are made on copies. You read a before/after review and replace the real files yourself with a command that asks three times. The model is told never to run it.
- What the model reads is sent to the model you use, as with any session. If you keep other agents' private notes on this computer, limit the check with `--platform`.

## Requirements

Python 3.8 or newer on the PATH (`py` on Windows, `python3` elsewhere). No packages to install.

Source and the GitHub editions: https://github.com/40n14/agent-selfcheck (MIT licence).
