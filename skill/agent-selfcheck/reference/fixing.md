# Fixing things after the owner approves

The check ends with a report. Fixing is a separate job. It starts only when the owner has read the report and named the items to fix, and it follows one rule above all:

**You never change a real file. You edit a copy, a person reviews the copy against the original, and only that person replaces the real file.**

The reason is data loss. An agent that tidies a memory file can drop the one line that mattered, and nobody notices until it is needed. With this flow, nothing an agent does is final: the worst a bad edit can do is waste a review.

## The flow

`SC` is short for the launcher plus the full path of the script, as the script prints it in every step.

1. **Take a copy.** For each file you were asked to fix:

   ```
   SC fix take "<file>" --why "<one sentence: what you will change and why>"
   ```

   The script keeps one copy as the untouched original (the review names where) and prints the path of the copy you work on. Edit only that working copy, with your normal editing tools. Do not open the real file for writing at any point.

   Write the reason in the language of the report. If it contains `$`, a backtick or quote marks, your shell may swallow them (in PowerShell, `"$24"` inside double quotes becomes empty): put the text in single quotes, or correct it afterwards with `SC fix why <number> '<text>'`. Read the reason back in `review.md`.

   - A new file (for example, a place to move old history to): `SC fix new "<path it should get>" --why "..."`, then write the content into the copy the script names.
   - A file to delete: `SC fix remove "<file>" --why "..."`. Nothing is deleted; the deletion is only proposed.

2. **Edit the copies.** One kind of change at a time. Re-read what you changed.

3. **Build the review.**

   ```
   SC fix review
   ```

   The script writes `review.md` with your reasons and a before/after comparison. It hides lines that look like keys or passwords in the comparison and the deletion preview. The “Why” field appears as written, so keep keys and passwords out of `--why`. When the text cannot be shown, the review gives the file paths for direct comparison. It flags changes to the real file since the copy was taken and prints a short message for the owner.

4. **Hand over and stop.** Give the owner that message and the path of `review.md`. Say plainly, every time, that **replacing cannot be undone**. Then wait.

5. **The owner replaces.** One `fix review` goes with one `fix apply`. If they agree, the owner runs `SC fix apply` themselves in an interactive terminal. Before replacing files, the script warns three times that the step cannot be undone and asks for a typed confirmation each time. Only reviewed copies that still match the review and whose targets still pass the conflict check are eligible. The owner can select a subset with `--only 1,3`. The round ends when the command has run its three confirmations and processed the changes, even if some were skipped or failed. Stopping at a confirmation leaves the round open, and so does a `fix apply` that finds nothing it may replace (run `fix review` again then). For changes that did not go through, start a new round the same way as the first: `fix take`, `fix new` or `fix remove`.

   **You must never run `fix apply`, including with terminal tools.** The script checks for an interactive terminal and cannot tell whether a person or an AI is typing. Do not pipe in answers, type into a terminal on the owner's behalf, or copy the files into place by hand. If the owner tells you "just apply it", give them the command to run.

6. **If the owner requests edits before replacing the files,** update the working copies and send an updated review for approval. After the round ends, take fresh copies for any further edits.

## What the script guards against

- **Someone else writing to the same file.** If the real file changes after you took your copy, that change is marked as a conflict and will not be replaced. Redo the edit from the current version in a new round, after the owner's `fix apply` has closed this one (until then `fix take` gives back the old copy).
- **Private places.** `fix take` refuses names such as `secrets`, `private`, `diary`, `.env`.
- **Silent loss.** A file over 300 bytes that shrinks to less than a third is flagged for the owner to look at closely. If the file is too large to show the comparison, the review gives only the two paths for direct comparison.
- **Losing the original.** A copy of every original is kept in the fix folder until the owner deletes it. Tell the owner where it is, and still treat a replacement as final: once the real file changes, every agent on the machine starts acting on the new text, and that cannot be taken back.

## Who should do the fixing

- **A model at least as capable as DeepSeek flash 1017** (the default; no practice round needed), **or one that fully passed the practice round:** all approved fixes, including shortening files and merging notes.
- **Any other model** (a less capable model whose user skipped the round, passed for single lines only, not passed, or run through `run --api`): do not fix anything. Tell the owner that a model that passed, or the owner by hand, should make the changes. You can still explain an item.

Reading carefully (which the practice round measures) does not make a model's edits safe. What makes them safe is the review: every change is shown to a person before anything is replaced.

An approval covers the items named and nothing else. "Fix the broken paths" is not permission to shorten a memory file you happened to open.

## Before you propose a deletion or a rename

Search for who uses the thing first: instruction files, skills, scripts, settings, and the config of other tools on the machine. If anything points at it, say so in the `--why` and let the owner decide. "Nothing here mentions it" has been wrong before.

## When shortening a file

- Keep what the agent needs to act: current state, standing rules, how to do the recurring thing, open questions. Move day-by-day history out to a separate file (`fix new`) instead of dropping it.
- Do not drop the owner's own words where a rule came from them. A short quote with its date is worth its space.
- If the file's index line no longer describes it, take a copy of the index too and update the line.

## When two places disagree

Do not pick a winner yourself unless one side is plainly the later decision and says so. Otherwise ask the owner which is right, then change the other to match.

## Afterwards

When the owner has replaced the files, run `SC scan` again: the findings for the fixed items should be gone and no new ones should have appeared. Then tell the owner in plain words what was changed, what you verified, what you decided on your own, and what was left undone and why. If you made a mistake along the way, say so; a mistake the owner knows about can be fixed.
