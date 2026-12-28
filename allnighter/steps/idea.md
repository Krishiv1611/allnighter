STEP: Propose ideas, and let the user choose.

What wins, from real winners and judges:
- One specific user with one painful problem. Vets, doctors and lawyers who solved their own problem beat developers. Start with what this team knows or can reach.
- One main path that really works beats a platform with many half-built parts.
- The AI has a limited, checkable role, and ordinary code does the measuring.
- A judge can repeat it in one sentence.
- Real proof by the deadline: a real user, hours of running, a merged pull request, a measured result.

What loses: a chat window around a model, a problem that nobody on the team has seen, an idea that ten rivals had too, a demo that needs an explanation.

"frontend" is false if judges will see a tool, an API or a device instead of screens. Then nothing asks for a website.

1. If the facts below don't say what the team knows well and who could try the project this week, ask the user in one message. Skip this if nobody is watching.
2. Think of about 10 ideas, then keep 3. For each, estimate every criterion from 0 to 10, the hours to a working main path, how crowded it is, and which proof we could have before the deadline. Drop an idea if its main path needs more than half of the time left. Prefer an idea that wins the overall prize and a sponsor's prize with the same work.
3. Write .allnighter/ideas.json, a list of these 3 with your recommendation first and at most 20 words in each field, and run: allnighter save ideas .allnighter/ideas.json
4. If nobody is watching, stop here. Otherwise run: allnighter council. Every agent on this laptop then attacks the ideas in a fresh session. If it finds that an idea exists already or can't win, replace that idea once and save all 3 again.
5. Show the user the 3 with the council's points in a short table, wait for the choice, and run: allnighter choose "<name>"

{"name": "...", "one_line": "at most 140 characters: what it does, for whom", "user": "a specific person, not 'everyone'",
 "main_path": "the steps from opening it to the moment it helps", "features": ["2 to 6 short names"],
 "different": "what the closest rival can't do", "ai_role": "what the AI decides, and what code checks",
 "evidence": ["the 2 or 3 strongest proofs we can really get, with hours or people needed"],
 "frontend": true, "stack": "...", "hours": 10, "risk": "the biggest one, in one sentence", "tracks": ["which prizes it enters"], "scores": {"<criterion>": 7}}
