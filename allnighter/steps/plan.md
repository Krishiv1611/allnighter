STEP: Split the work so that every teammate's agents have something to do.

1. Write .allnighter/tasks.json, a list of 6 to 15 tasks:

[{"title": "...", "done_when": "something that anyone can check", "kind": "feature", "files": ["folders it owns"],
  "person": "GitHub name or empty", "agent": "claude, codex, antigravity or empty", "first": true, "notes": "only what isn't obvious"}]

2. Rules:
- "first": true only for the ugly but complete main path, deployed at a public address. Nothing else starts before it. It must work before half of the time is over.
- After that, tasks must not touch the same files, so agents can work at the same time.
- Spread tasks over the people and agents below, so that no single account reaches its limit.
- Kinds: feature, design, fix, evidence. Start evidence that needs hours or other people early.
- One task writes a README with a screenshot, install steps, how it works and measured results. AI judges compare it with the code.
- One task writes the demo steps (see below).
- Leave the last 15% of the time free. Allnighter freezes features then.

3. The demo steps are used for checks and for the video. Save them when the main path works: allnighter save demo .allnighter/demo.json
{"url": "https://...", "steps": [{"click": "Try it"}, {"type": "My dog ate chocolate", "into": "Describe the problem"}, {"press": "Enter"}, {"see": "Urgent"}]}

4. Show the user the plan in a short table. Then run: allnighter save tasks .allnighter/tasks.json
