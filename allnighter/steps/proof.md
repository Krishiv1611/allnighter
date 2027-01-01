HOW TO RECORD PROOF
- Decide what counts as right before you look at the results. Use real examples that you didn't write yourself, and name where they come from.
- Report what really happened. "17 of 20" with the 3 failures explained convinces more than "100%". Never remove examples that failed.
- Compare with the simple alternative on the same examples, for example a keyword search or the model without our code.
- A benchmark is a program in the project that anyone can start again. Let it print every number, and put the summary on its last line. Then: allnighter evidence measure "17 of 20 real menus right, a keyword search 9" --task <id> -- python evidence/benchmark.py
- A long run goes on without you: allnighter evidence run "Ran alone for 6 hours" --hours 6 --background --task <id> -- python agent.py
  At most 10 hours at a time. What needs longer saves each result at once, and goes on where it stopped.
  To try something again and again, such as a public address every minute: --every 60 -- curl -fsS https://our-app
  First run the command once for a minute yourself. If a long run fails, it becomes a task with its last output.
- A page, a file or a merged pull request: allnighter evidence add "5 parents tried it" evidence/parents.md --task <id>
  A person must confirm that a page or file shows the claim. Never confirm it yourself.
- Anything that contacts other people or publishes something needs the user's clear yes first.
These commands finish the task by themselves. Commit the folder evidence, and add the result to the README near the top, with a link to its report.
