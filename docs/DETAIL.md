# Agent self-check

AI agent configurations tend to degrade silently: notes reference outdated information as current, paths point to deleted folders, multiple files give conflicting answers, and files loaded in every session accumulate unnecessary content. This plugin adds the **agent-selfcheck** skill, which identifies these issues and presents them in a structured report.

## How to use

Start a session and say "run a self-check" (or 自检). The model:

1. lists the AI agents found on this computer;
2. scans the configuration at the depth you choose — script-based checks only, plus evaluation of dated entries (default), or a full read of every file;
3. writes a report and stops.

The skill was calibrated with DeepSeek flash 1017. DeepSeek flash and stronger models start immediately without a practice round. A weaker model, or one that is uncertain of its own capability, will ask whether to run a two-minute practice round on sample files.

## What it checks

DeepSeek Harness (`~/.dsh/AGENTS.md`, skills, profile patches, scheduled tasks), Claude Code, Codex, Gemini CLI, Cursor, OpenCode, Windsurf and the shared `~/.agents` folder, plus project folders you specify.

## Safety

- The check modifies nothing. The script writes only its own records under `~/.agent-selfcheck`.
- Folders and files named `secrets`, `private`, `diary`, `.env`, `credentials` or `sessions` are never opened.
- Fixes are written to copies. The user reviews a before-and-after comparison and runs the replacement command manually; the command requires three confirmations. The model is instructed never to run it.
- Content read during the check is sent to whichever model is in use, as in any session. If other agents' private notes reside on this computer, use `--platform` to restrict the scope of the check.

## Requirements

Python 3.8 or newer on the PATH (`py` on Windows, `python3` elsewhere). No additional packages are required.

Source and the GitHub edition: https://github.com/40n14/agent-selfcheck (MIT licence).
