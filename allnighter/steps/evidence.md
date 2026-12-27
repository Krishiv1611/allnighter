STEP: Collect proof that this really works.

Choose the strongest proof that fits this project and the time left. Suggest 2 or 3 to the user, with the time and help each needs:
- An agent: let it do real work alone for 6 hours, and count finished, failed and rescued tasks.
- A pull request tool: real fixes merged by maintainers who don't know us. Only useful fixes, never many small ones, and follow each project's rules about AI.
- An app: 3 to 5 people from the target group try it. Record what they did and one exact quote, with their permission.
- A model or tool: a public benchmark, or 20 real examples, against the simple alternative. Report the failures too.
- A service: keep it running and test it every minute.

Anything that contacts other people or publishes something needs the user's clear yes first. If the user has no time for evidence, go on: allnighter skip evidence

Python checks merged pull requests and runs. For a page or a file, ask the user to read it and to confirm that it shows the claim, in the app or with: allnighter evidence confirm <id>. Never confirm it yourself.
  allnighter evidence add "Merged into <project>" https://github.com/owner/name/pull/12
  allnighter evidence add "5 vets tried it" evidence/interviews.md
  allnighter evidence run "Ran alone for 6 hours" --hours 6 -- python agent.py
  allnighter evidence run "Answers every minute" --hours 6 --every 60 -- curl -fsS https://our-app
Start long runs in their own terminal window. "allnighter evidence list" shows all of them.
If a run fails, keep it, fix the cause and run again. "It failed after 2 hours, and we fixed that" is a good story.
