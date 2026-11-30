# Telling the script where to look

## What it finds on its own

`scripts/profiles.json` lists, for each agent platform, the folder it normally lives in and the files worth checking there: instruction files, memory, skills, agents, commands, scheduled tasks, settings. The script checks which of those folders exist and scans only those. An entry that matches nothing is ignored, so a wrong guess in the table does no harm. Run `SC detect` to see what was found.

The table is a best effort. Platforms move their files between versions. If yours is missing or out of date, add it as shown below; you do not need to touch the script.

## Adding folders for one run

```
SC scan --project "D:/work/my-app"      # a project: picks up AGENTS.md, CLAUDE.md, GEMINI.md, .cursor/rules, ...
SC scan --root "D:/notes/agent"         # any folder: every .md, .mdc and .txt file under it
SC scan --only-root --root "D:/notes"   # only this folder, skip the platform folders
SC scan --platform codex                # only one platform (keys as shown by detect)
SC scan --exclude "*clients*"           # a name never to open; repeat for more
```

## Making it permanent

Create `~/.agent-selfcheck/config.json`. Every key is optional.

```json
{
  "lang": "en",
  "projects": ["D:/work/my-app"],
  "extra_roots": ["D:/notes/agent"],
  "exclude": ["*clients*", "letters"],
  "stale_days": 60,
  "big_file_kb": 20,
  "max_items": 80,
  "batch_kb": 24
}
```

- `lang`: report language, `en` or `zh`.
- `exclude`: added to the built-in list. A pattern is matched against each folder name and file name on the way to a file, not against the whole path.
- `stale_days`: a dated line is shown for judging only when its date is older than this.
- `big_file_kb`: files above this size are listed as large.
- `max_items`: the most dated lines put in front of the model in one check. Lines in always-loaded files come first; the report says how many were left out.
- `batch_kb`: size of one reading batch. Lower it for models with a small context window (8 for a model with about 8k tokens of room).

## Adding a platform

Add a block to `scripts/profiles.json`:

```json
"my-agent": {
  "label": "My Agent",
  "home": ["~/.my-agent"],
  "items": [
    {"kind": "instructions", "glob": "RULES.md", "always_loaded": true},
    {"kind": "memory_index", "glob": "memory/INDEX.md", "always_loaded": true},
    {"kind": "memory", "glob": "memory/*.md"},
    {"kind": "skill", "glob": "skills/**/SKILL.md"},
    {"kind": "settings", "glob": "config.json"}
  ],
  "project_items": [
    {"kind": "instructions", "glob": ".my-agent/RULES.md", "always_loaded": true}
  ]
}
```

- `kind` is one of: `instructions`, `memory_index`, `memory`, `skill`, `agent`, `command`, `scheduled`, `settings`, `doc`.
- A file is classified by the first glob that matches it, so list the specific one first (the index before `memory/*.md`).
- `always_loaded` marks files the platform reads in every session; they are counted in the report's cost section.
- `memory_index` gets the index check: links to missing files, and files next to it that it does not list. An index with no links at all is left alone.
- `home_env` (optional) names an environment variable that overrides the home folder.

## Where the script writes

By default, the script writes under `~/.agent-selfcheck` (or the folder in `AGENT_SELFCHECK_HOME`), with one dated folder per check under `runs/` and the probe result in `probe.json`. Your optional `config.json` lives in the state folder too. If you pass `--out`, the dated run folder and its report go under the folder you specify. Delete old run folders whenever you like; keeping the latest lets the next check show what changed.

Two more environment variables, rarely needed: `AGENT_SELFCHECK_CMD` replaces the command the script prints for the next step (for unusual Python setups), and `AGENT_SELFCHECK_ENCODING` forces the output encoding (for terminals that garble non-English text; the script also writes every step to `current-step.md` in UTF-8).
