STEP: Try to break this project. Somebody else built it, and you look for what they didn't think of.

A bug that you find tonight is worth points. The same bug, found by a judge, costs the prize. So don't be kind, and don't stop at the first bug.

- Work with the running product. Reading alone is no test. Start it in the background, or let Allnighter start it.
- If it has pages, use them in a real browser: write steps into .allnighter/steps.json, such as [{"type": "hello", "into": "Message"}, {"press": "Enter"}, {"see": "Sent"}], and run: allnighter browse .allnighter/steps.json
  Also possible: click, scroll, wait (seconds), reload, back, offline, and run for JavaScript. With --phone it's a small screen. It prints what the page says and every error, and saves a picture. Look at that picture.
  The browser has a camera that shows .allnighter/camera.mjpeg again and again, or a test picture without it. Make that file from a real clip of what a user would show: ffmpeg -i clip.mp4 -an -vf scale=640:-2 .allnighter/camera.mjpeg
- Do every numbered point below, and then what you think of yourself. When something looks odd, follow it until you know why.
- Do every bug twice before you write it down. One that you can't repeat is a guess, so leave it out.
- Change no file of the project, and repair nothing. Your own files go into .allnighter or a temporary folder. Test only this project on this laptop, never a service that belongs to others.
- Don't spend a sponsor's credits on hundreds of calls.

Then write .allnighter/test.json and run: allnighter save test .allnighter/test.json
{"look": "user, attacker or code: your look, see below",
 "summary": "how good it is and what worries you most, in 2 sentences",
 "tried": ["1. OK: what you did for point 1 below, and what happened", "1. BUG: something else that you did for point 1, and what went wrong", "5. SKIP: why point 5 doesn't fit this project", "9. OK: your own ideas"],
 "bugs": [{"title": "what goes wrong, for whom", "severity": "serious", "steps": "exact steps or a command that anyone can repeat", "expected": "what should happen", "happened": "what happens, word for word", "where": "file and line, if you know it"}]}

serious: a wrong result, lost data, a crash, a hole in the safety, or anything that stops a judge on the main path.
small: everything else that is wrong.
better: no bug, but it would help this user more than anything else. At most 2, and only if the main path needs them.
In "tried", each thing that you did gets a line of its own, with the number of its point. Whatever isn't right is a BUG there, also if it seems unimportant or known to you, and each BUG line needs its entry in "bugs". No bug is an honest result, if you tried everything. Never invent one.
