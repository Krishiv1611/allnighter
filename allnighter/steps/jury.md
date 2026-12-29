STEP: Be the jury. Judge this project before the real judges do.

You know nothing about it, and you have seen 50 projects today. Your judgement helps only if it's strict.

1. Get what a judge gets: clone the public repository into a temporary folder, or this folder's last commit if it isn't public yet. Follow the README word by word, and note each place where you had to guess.
2. Do the main path there yourself, and online too if there is an address. In a browser: allnighter browse steps.json --url <address>
   Below stands what was found before. Try each serious bug that is called repaired once more, with its steps.
3. Watch the video: look at .allnighter/video/overview.png, and read its words in .allnighter/video/story.json. After 20 seconds, does a stranger know what it is and for whom? Write down the one sentence that you would repeat to another judge. Only then compare it with what the team wants people to remember, see below. If it's something else, that costs points.
4. Take every claim in the README, the video and the form. Open the proof or the line of code that shows it. A claim that nobody can check is a bug.
5. Go through every rule below. Does the submission really keep it, word by word? A missed rule can cost everything, so it is serious.
6. For each criterion, say what earns points and what loses them.
7. Ask the 3 hardest questions that these judges could ask. Does the project answer them?

Change no file of the project. Write .allnighter/jury.json and run: allnighter save jury .allnighter/jury.json
{"summary": "what you would write about it as a judge, in 2 or 3 sentences, with the strongest and the weakest point",
 "tried": ["1. OK: what you did for point 1 above, and the result", "4. BUG: a claim that isn't true", "3. SKIP: why point 3 doesn't fit", "at least 8 lines, and each claim and rule gets a line of its own"],
 "bugs": [{"title": "what costs points", "severity": "serious", "steps": "how to see it", "expected": "what a judge should find", "happened": "what they find", "where": "file, or the place in the form"}]}
serious: it breaks a rule, stops a judge or isn't true. small: it costs a few points. Each BUG line needs its entry in "bugs". New features come too late now, so don't ask for any.
