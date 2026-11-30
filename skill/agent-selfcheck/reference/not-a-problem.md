# Things that look like problems and are not

Each of these was reported by mistake in a real check. Do not report them.

- **The same file under two paths.** A folder can be a link (symlink or junction) to another folder. Then every file in it appears twice. That is one file, not a duplicate. The script lists these as "same file reachable by two paths".
- **An index that links to a file in another folder.** A link like `../other/notes.md` is fine if the file is there. Check the real location before calling it dead.
- **A path in an example.** "Write paths like `/home/me/project`" is showing a format, not pointing at a file.
- **A path on another machine.** Notes about a server, a handheld or a phone contain paths that do not exist here. The script skips the ones it can recognize; the rest are for the owner to recognize.
- **A drive that is not plugged in.** A missing drive letter usually means a removable disk, not a mistake. The script lists these apart.
- **A line that says something was deleted or moved.** "Removed `D:\old` on the 3rd" names a path that should not exist. The script marks these as probably fine.
- **A dated record of what happened.** History is supposed to be old. Only statements about the present or future can be out of date.
- **A lasting rule with a start date.** "Since March, reply in Chinese" is still a rule.
- **Two versions kept on purpose.** A draft and a final, a template and its filled copy, an old version kept as a record.
- **A file changed today.** Another session or another agent may be working in it right now. Its half-finished state is not a finding. The script lists files changed in the last 24 hours; leave them alone.
- **Files that belong to the platform itself.** Built-in or vendor-synced skills, caches, the app's own backup and snapshot folders. The owner did not write them and usually cannot or should not edit them. A broken path inside a vendor skill is the vendor's business.
- **A missing state file that is created on demand.** Some programs write a file only when something first happens. If the instructions that mention it say so, its absence means "nothing yet".
- **Style.** Wording, tone, formatting, heading levels, a language you would not have chosen. The check is about whether the setup is true and usable, not whether it is pretty.
- **Size by itself.** A long reference file that is read only when needed costs nothing day to day. Size matters for files loaded in every session; for the others, report BLOAT only when most of the file is history nobody will need.
