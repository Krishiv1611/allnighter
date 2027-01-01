STEP: Find the best idea, and let the user choose. No other step decides as much, so take the time that the facts below give you.

What wins, from real winners and judges:
- One specific user with one painful problem. Vets, doctors and lawyers who solved their own problem beat developers. Start with what this team knows or can reach. Or, more rarely: one moment so astonishing that people film it, although nobody asked for it.
- One main path that really works beats a platform with many half-built parts.
- The AI has a limited, checkable role, and ordinary code does the measuring.
- It is strong twice. It earns points on each criterion, the heaviest first. And a tired person who saw forty entries remembers it in the evening, and argues for it. See below who judges and how.
- A judge can repeat it in one sentence, and sees its best moment work within 30 seconds.
- Real proof by the deadline: a real user, hours of running, a merged pull request, a measured result.
- Where a sponsor's tool counts, the product is impossible without it.

What loses: a chat window around a model, a problem that nobody on the team has seen, an idea that ten rivals had too, a demo that needs an explanation, a correct and useful idea that nobody remembers, and a clever show that earns no points on the criteria.

1. If the facts below don't say what the team knows well and who could try the project this week, ask the user in one message, and save it: allnighter about "..." Skip this if nobody is watching.
2. Read what the team found out, if there is something below, and say for each what you do with it. Then choose the 5 strongest ideas: from the list below, two of them joined, or your own if it's better. Repair what the council says they lose with. Drop an idea if its main path needs more than half of the time left.
3. Check each of the 5. This is the real work, so don't guess:
   - Is the problem real? Find the people who have it, in forums, reviews, issues, studies or news. Copy their exact words with the link. One of the two can be a teammate who has the problem: {"quote": "...", "who": "<their name>"}, copied from what the team says about itself. If nobody complains, drop the idea, unless it wins by wonder: then "wonder": true needs no quotes, but you must have built its moment small and seen it work.
   - Does it exist? Search the web for products, and run allnighter scan "<the words that the list suggests>". It saves nothing, so read what sounds close, and keep what does something similar: allnighter scan --keep <owner/name>. Then open the closest rival's repository, read its README and main code, and note what it does well and what it can't do.
   - Who pays? Somebody who complains isn't somebody who pays. Find who decides, and what they pay today for the closest thing or for the hours that the problem costs: prices, budgets, tenders, subscriptions. If the first user doesn't pay, look for others with the same problem who do, and widen the idea to them. Where nobody pays for such things, such as free tools or public data, find who would adopt or fund it. If you find nobody, say so in "payer" with "none". The council looks for it too.
   - Is there a better user, or a narrower problem, inside this idea? The first version is rarely the best one.
4. Try the riskiest part of the best 2 in a new folder inside the computer's temporary folder, about 20 minutes each: one real call, one real document, one real page. Follow the rules about credits. If a key or a tool is missing, say so and try what you can without it.
5. Keep 3. At least one of them is an idea that somebody loves, even if another one shrugs, because an idea that all find fine wins nothing. None of them is what any AI suggests to every team. Recommend the one that is strong in both: on the criteria and with the people who judge. Test the second part: say its sentence as a judge would tell it to another judge. If it sounds like ten other entries, find a sharper user or a stronger moment first. Write .allnighter/ideas.json, a list with your recommendation first and at most 20 words in each field, and run: allnighter save ideas .allnighter/ideas.json
   Python opens each link and looks for the quote, so copy it exactly.
6. If nobody is watching, stop here. Otherwise run allnighter next again: every agent on this laptop attacks the ideas in a fresh session, then you answer the council, and then the user chooses. Nobody can choose before that.

"frontend" is false if judges will see a tool, an API or a device instead of screens. Then nothing asks for a website. Prefer an idea that wins the overall prize and a sponsor's prize with the same work.

{"name": "...", "one_line": "at most 140 characters: what it does, for whom", "user": "a specific person, not 'everyone'",
 "main_path": "the steps from opening it to the moment it helps", "moment": "what a judge sees working in the first 30 seconds and still tells others in the evening", "features": ["2 to 6 short names"],
 "need": [{"quote": "exact words of somebody who has the problem, or of a study", "source": "https://..."}, {"quote": "...", "source": "https://..."}],
 "payer": {"who": "who decides and pays, or adopts it", "now": "what they pay or do today", "quote": "exact words or price that show it", "source": "https://..."} or, if you found nothing, {"who": "...", "none": "where you looked, and what you didn't find"},
 "rivals": [{"name": "owner/project or product", "does": "what it does well", "lacks": "what it can't do, seen in its code or README"}],
 "different": "what the closest rival can't do", "sponsors": {"<tool>": "what it does in the main path that nothing else could"},
 "tried": "OK, FAILED or NOT YET, then what you tried of the riskiest part and what happened, such as NOT YET: no API key. Needed for your recommendation",
 "ai_role": "what the AI decides, and what code checks", "evidence": ["the 2 or 3 strongest proofs we can really get, with hours or people needed"],
 "frontend": true, "stack": "...", "hours": 10, "risk": "the biggest one, in one sentence", "tracks": ["which prizes it enters"], "scores": {"<criterion>": 7}}
