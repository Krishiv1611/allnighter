STEP: Learn who we are up against, and what wins here.

1. Find rivals. This costs no tokens, so search widely. The hackathon's own name is searched by itself. Add 5 to 8 short searches for the most likely ideas:
   allnighter scan "voice triage agent" "pull request reviewer" ...
2. Find earlier winners with your web search: this hackathon's past editions, the same organiser or sponsor, and 2 or 3 large recent hackathons with the same theme. Take 8 to 15 winners. Prefer the organiser's own announcement. If a site blocks you, use another source.
3. Write .allnighter/winners.json:

{"projects": [{"name": "...", "event": "...", "prize": "...", "what": "at most 15 words", "why": "the stated reason, or unknown", "source": "https://..."}],
 "lessons": ["at most 6 patterns that you can see in these winners, each with an example"],
 "crowded": ["ideas that many rivals already build"], "open": ["problems that nobody here solves yet"]}

4. Run: allnighter save winners .allnighter/winners.json
