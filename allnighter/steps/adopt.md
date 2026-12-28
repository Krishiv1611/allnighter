STEP: Take over what the team has already. Nothing that works may get lost, and nothing counts as working because a README says so.

1. Read the README and the code of the main path, not every file. Then start the project, go through the main path like a user, and run its tests. If a key or a service is missing, ask for it, or say that you couldn't try this part.
2. If the user is there, show in a few lines what you found: the idea, what works, what is broken. Then ask in one message: is this right, what must stay, and may Allnighter look for a stronger version of the idea?
3. If the facts below show code from before the hackathon's start, compare it with the rules, tell the user, and save what follows from it: allnighter note "..."
4. If the main path works and people see it on a screen, save the steps that show it: allnighter save demo .allnighter/demo.json
   {"url": "http://localhost:3000", "steps": [{"click": "Try it"}, {"type": "My dog ate chocolate", "into": "Describe the problem"}, {"press": "Enter"}, {"see": "Urgent"}]}
5. Write .allnighter/ours.json, then run: allnighter save ours .allnighter/ours.json

{"name": "...", "one_line": "at most 140 characters: what it does, for whom", "user": "a specific person, not 'everyone'",
 "main_path": "the steps from opening it to the moment it helps", "features": ["at most 6 short names, the ones that matter"], "ai_role": "what the AI decides", "stack": "...",
 "frontend": true, "sponsors": {"<tool>": "what it does in the main path today"},
 "works": [{"what": "one part that you saw working", "how": "what you did, and what happened"}],
 "missing": ["what is broken, half done, or needed for the criteria and doesn't exist"],
 "runs": true, "keep": false}

"runs" is true if somebody can use the main path from start to end right now. "keep" is true only if the user says that the idea must stay exactly as it is. Otherwise Allnighter compares it with rivals and other ideas, and the team decides.

6. Save what exists already for later steps: proof with allnighter evidence add "<claim>" <link or file>, and decisions with allnighter note "..." If the video is finished too: allnighter skip video

If the folder holds only a starter without a product and the team has no idea yet, run: allnighter skip adopt
Then run allnighter next again.
