STEP: Split the work so that every teammate's agents have something to do.

1. Write .allnighter/tasks.json, a list of 5 to 12 tasks. Each one costs a new session, so make it worth one: about 1 to 3 hours of a person's work. Join small things that belong together.

[{"title": "...", "done_when": "something that anyone can check", "kind": "feature", "files": ["folders it owns"],
  "person": "GitHub name or empty", "agent": "claude, antigravity or empty", "first": true, "by_hand": false, "settles": ["test_first"], "notes": "only what isn't obvious"}]

2. Rules:
- A task's "title" has at most 60 characters and says the result (for example: "Menus in Hindi are read correctly"). Put details into "notes" or "done_when". For "by_hand" tasks, start with a verb and say how long it takes.
- "first": true only for the ugly but complete main path on one laptop. Nothing else starts before it, so begin it with the riskiest part. It must work before half of the time is over.
- The council's points against our idea (see below) become the first tasks, because the idea can still change now. Each of "pays", "loses", "doubt" and "test_first" needs a task with "settles" that finds out if the council is right. One task can settle several, and the main path can settle "test_first". Its "done_when" names the result that would prove the council right, and what we change then. Words in the pitch settle nothing. Give these tasks "files" of their own, so that they can run beside the main path. For "pays", ask real people who decide about money, and also let an agent look for what they pay today.
- "by_hand": true for what only a person can do: pressing "Put it online" on the page Check as soon as the main path works (Allnighter uses GitHub Pages or Vercel, and newer versions follow by themselves), making accounts and keys, asking real users. Give every "by_hand" task "minutes" (how long a person needs), "criterion" (one of the hackathon's criteria), and "ready" (the prepared message, form answers, exact link, or ordered steps so the person only copies or opens it). For messages to people, an agent finds the people and writes each one a message first (allnighter how people), so never plan "ask 5 people you know". Never send, post, sign up, or submit anything yourself — that stays with the person. Agents skip these, and the user sees them in a list. Give the ones that the main path waits for "first": true and "until": "Wed 30 Dec, 12:00", because people must do them now. If one can fail, such as an account that needs approval, say in "notes" what we do without it, and by when we decide.
- The idea's "moment" belongs to the main path. A judge reaches it within 30 seconds, without an account or an explanation, so the first task builds it and nothing gets in its way.
- Every criterion needs a task that earns its points, and the heaviest ones need the most. Each prize we enter needs its sponsor's tool in the main path, not at the edge. The first task says what each tool that counts does there.
- If the main path needs an AI service, it must also work when that service fails or its quota is used up: with a saved example that is clearly labelled as one. Judges may come days later.
- Paid calls: the first task also puts every call to a sponsor's API into one place of the code, which reads the API's address from its environment variable.
- After that, tasks must not touch the same files, so agents can work at the same time.
- While one agent builds the main path, the others wait, unless a task has "files" of its own that the main path doesn't touch. So give the main path its "files" too, and plan at least two such tasks: realistic sample data, labelled examples for a benchmark, or a page of its own.
- Spread tasks over the people and agents below, so that no single account reaches its limit.
- Kinds: feature, design, fix, evidence. Start evidence that needs hours or other people early. No run may need more than 10 hours at a time, because people switch their laptops off: ask for a number of results over several days instead, such as "50 finished rounds". An evidence task also gets "proof_kind": users (real people used it), expert, merged, run (hours without help), benchmark or tests. It counts as done when its result is recorded, and nobody plans the same proof again.
- One task writes the README (screenshot, measured results, how it works, install steps), and saves the demo steps (see below). AI judges compare the README with the code.
- Plan so that everything is finished when new features stop (see below). The time after that belongs to repairs, the video and the form.
- If the team found something out (see below), decide about each finding, and build the plan on what is worth it.

3. The demo steps are used for checks and for the video. Python knows go, click, type (with into), press, see, scroll (pixels) and wait (seconds). A name is the visible text, or css=... for anything without one. After a click, "see" must name something that wasn't there before. Save them when the main path works: allnighter save demo .allnighter/demo.json
If the product doesn't run in a browser, such as a device or an app for phones, Python can't record it. Then plan a task with "by_hand": true right after the main path: a person films 3 clips of 10 to 20 seconds of it, into the project's folder video-clips.
If the product uses a camera: the browser has a camera that shows .allnighter/camera.mjpeg again and again, or a test picture without it. Make that file from a real clip of what a user would show: ffmpeg -i clip.mp4 -an -vf scale=640:-2 .allnighter/camera.mjpeg
{"url": "http://localhost:3000, later the public address", "steps": [{"click": "Try it"}, {"type": "My dog ate chocolate", "into": "Describe the problem"}, {"press": "Enter"}, {"see": "Urgent"}]}

4. Show the user the plan in a short table. Then run: allnighter save tasks .allnighter/tasks.json
