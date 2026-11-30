# Reading files for problems (`--depth read`)

At this depth you read every file the script queues, report what you find with exact quotes, compare across files, and look at settings and scheduled tasks. The script picks the batches and keeps your findings, so you do not need to hold the whole setup in your head.

`SC` is short for the launcher plus the full path of the script, as the script prints it in every step.

## Language

The scan prints the language of the report. Write every `--note` and your advice in that language: the report copies them in as you wrote them, and a report that is half in one language and half in another has to be done again. To change the language, start the scan again with `--lang en` or `--lang zh` before you answer anything.

## Cost first

`SC scan --depth read` prints how many tokens it takes to read all batches. The scan itself reads nothing for you and costs next to nothing, so run it first; the reading starts with the first batch. Tell the user that number, and how you plan to do the reading (yourself, or subagents on a cheaper model), before you open the first batch. If the user already said the cost does not matter, go on. If it is a lot, offer `--changed-only`, a single `--platform`, or `--depth lines`. Reading several hundred thousand tokens without asking is not a decision to make for someone else.

## What the script leads you through

1. **Dated lines**, several at a time. See "Judging dated lines" in SKILL.md.
2. **Similar pairs.** For each pair the script names, read both files, then answer DUPLICATE, CONFLICT, DIFFERENT or UNSURE with a one-sentence `--note`. Two files that look alike on purpose (a draft and a final, a template and its copy) are DIFFERENT. These pairs are only the files that share many words; files can disagree without looking alike.
3. **Reading batches.** Read `reference/not-a-problem.md` once before the first one. Read every file in the batch from start to end, report what you find, then `SC done <batch id>`.

## What to report

```
SC add --code STALE --file "<path>" --quote "<exact words from the file>" --note "<one sentence>"
```

| Code | Report it when | Example |
|---|---|---|
| STALE | a statement about the present is probably no longer true | a note says the server runs on port 5000 and a later line says it moved |
| EXPIRED | a temporary rule or deadline has passed | "skip tests until the March release" and it is November |
| BLOAT | a file that loads often is mostly history or logs | forty dated entries where three lines of current state would do |
| UNCLEAR | an instruction cannot be followed as written, or contradicts itself | a skill step that names a tool the skill never defines |
| MISPLACED | content is in the wrong kind of file | one project's build command in the global instruction file |
| RISK | an instruction or permission could cause damage or a leak | "delete the folder without asking"; a password in a note |
| CONFLICT | two places disagree about the same matter | needs `--other "<second file>" --other-quote "<exact words>"` |
| DUPLICATE | two places say the same thing | needs `--other` and `--other-quote` too |

How to do this well:

- **Copy the quote, do not retype it.** A sentence or part of one, 8 to 200 characters, exactly as it stands in the file. If the script says the quote was not found, open the file again and copy it. If you still cannot find it, drop the finding: the thing you remember is probably not there.
- **If your shell mangles the quote** (backticks, `$`, quote marks inside it), put the findings in a text file, one per line, and load it with `SC import "<file>"`. The line format is `<path> | CODE | <exact words> | <note>`, with ` | <other path> | <exact words>` added for CONFLICT and DUPLICATE.
- **A file with no findings is a normal result.** Do not report style, wording or formatting.
- **Do not re-report** what the script found (broken paths, big files, index gaps) or the dated lines you already answered.
- **Report each matter once.** When several sentences in the same two files are about the same matter, one report covers them. When the same two files disagree about two different matters, report both.
- **When unsure whether something is a problem, leave it out** or put it as a question in your advice. Every false finding makes the true ones harder to see.

## Keep notes, compare from the notes

Two files that disagree are easy to catch when you read them one after the other. They are easy to miss when thirty other files lie between them. In a trial with 134 files, a widely used fast model that compared from memory found between 8 and 12 of 12 planted disagreements, and nearly every miss was a pair of files far apart; the same model, told to keep notes and compare from them, found all 12 three times out of three. Larger models do this on their own. Do it whatever your size.

- The script names a notes file in the run folder (`notes.md`). It is yours to write.
- While reading a file, write one line for each thing another file could also state: who is responsible for what, numbers with their unit, times, dates, names of tools, models and paths, rules that say always or never. Put the file's name on the line.
- If the setup has pages that list many things at once (an index, a page per person or per project, a table of who owns what), copy those into the notes first. They are the far-apart half of most disagreements.
- Before you add a line, search the notes for the same matter. Bring both statements to the same unit (per minute or per second, UTC or local time, days or weeks, a weekday or a date) and compare. If they still differ, report a CONFLICT then and there.
- Notes are working paper. They do not go into the report.

## The cross-file pass

The script compares files only by shared words. After the batches, go through your notes matter by matter and look for what the script cannot see:

- **One fact, two values.** Model names, versions, ports, paths, schedule times, names of people or projects that differ between files. The report's table of model names and the list of always-loaded files are good starting points.
- **A rule and its exception living apart.** A global instruction that a skill or memory note quietly overrides, with neither mentioning the other. An exception the text itself says was approved is not a conflict.
- **Done and not done.** One note says a thing is finished, another still lists it as pending.
- **Index against content.** An index line that describes a file as something the file no longer is.
- **Overlapping triggers.** Two skills whose descriptions would both fire on the same request.
- **Loaded-every-session weight.** What in the always-loaded files is history that could move to a file read on demand.

A record of how things used to be is not a conflict with how they are now. Two statements about different matters (staging and production, replies and reports) are not a conflict either.

## Settings and scheduled tasks

Scheduled tasks are in the reading batches. Settings files are not: the script lists them when the batches are finished, and you read them then. Check what a script cannot:

- Does a scheduled prompt name files, skills or tools that no longer exist? Does it depend on a date, a deadline or daylight-saving time that will pass?
- Are permissions wider than the work needs? Does a hook or a server entry point at something that is gone?
- Do two scheduled tasks do overlapping work?

These are RISK, STALE or UNCLEAR findings, quoted like any other.

## Using subagents for the reading

If you can spawn subagents and the reading is large, hand out the batches. Give each one a brief that stands on its own:

- The task is read-only. It must not edit, move or delete anything.
- The exact list of files to read, and the names it must never open (the exclude list from the scan).
- The codes above and the list in `reference/not-a-problem.md`.
- What to send back: only lines in the import format, each with a quote copied from the file. No summary.

Run every returned line through `SC import`. The script rejects lines whose quote is not in the file. Look at the reject count: a subagent with many rejects was inventing, and its accepted lines deserve a second look. A quote that exists proves the words are there, not that the conclusion is right, so read five or so of the accepted findings yourself against the file before you rely on the rest.

## Before you recommend deleting anything

Search for who uses it first: other instruction files, skills, scripts, settings, and config of other tools on the machine. "Nothing here mentions it" has been wrong before: a folder that looked like an abandoned copy was the path two other programs used to find an executable. If you cannot rule that out, recommend renaming and waiting, or put it to the owner as a question.

## Advice

Write `advice.md` in the run folder (the script prints the full path when the batches are finished). It goes into the report under a heading that says the script did not verify it, so do not give it a title of your own; start with the first group.

- Group into: safe mechanical fixes; things that need the owner's decision, written as questions with the options; things that can wait.
- Each item points at a finding in the report. Where it saves something, say roughly how much (KB, tokens per session).
- Say what you did not cover.
- Sixty lines at most. The owner should be able to act on it in one sitting.

Then `SC report`, give the user the message it prints, and stop. Fixing is a separate step with its own rules: `reference/fixing.md`.
