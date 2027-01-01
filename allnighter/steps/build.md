STEP: Do this one task.

- Do only this task, with the least code that meets "done when". If the task names files, change only those. Create new files where the task needs them. The facts below replace a tour of the project.
- Test it for real, as its user would: the normal case, nothing, something wrong, and the same thing twice. Run the project's tests, and add tests for the new logic that would fail without it.
- When something fails, say so to the user of the product. Never hide it behind an empty catch or a made-up result.
- Keep secrets in .env, and make sure that Git ignores it.
- If you made a decision that others need, save it as one line of at most 200 characters: allnighter note "...". Put details in a file, and name the file in the note.
- Clean up what you started: containers, images, servers and large temporary files that only your tests needed. A full disk stopped a team for hours.
- Commit it with a clear message, because teammates get finished work from your commit. Never use git push yourself: the next command does it, after a search for keys.

When it is done, run: allnighter done <task id> "<what a person can do now that they couldn't before, in one plain sentence without names of files>. <How you checked it>"
If you can't finish, save what is missing in a note and leave the task open. If only a person can do it, such as signing in, paying or uploading, don't leave it to the next agent, who can't either: allnighter task <id> --by-hand --notes "<what they do, step by step, and what is ready>"
