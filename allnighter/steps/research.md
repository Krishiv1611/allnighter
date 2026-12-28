STEP: Learn what wins here.

The idea will be built on what you find here, so be thorough.

1. Find earlier winners with your web search: this hackathon's past editions, the same organiser or sponsor, and 2 or 3 large recent hackathons with the same theme. Take 8 to 15 winners. If a sponsor's tool counts here, find 3 or more winners of that sponsor's prizes too, and what they did with the tool. Prefer the organiser's own announcement. If a site blocks you, use another source.
2. Write .allnighter/winners.json:

{"projects": [{"name": "...", "event": "...", "prize": "...", "what": "at most 15 words", "why": "the stated reason, or unknown", "source": "https://..."}],
 "lessons": ["at most 6 patterns that you can see in these winners, each with an example"],
 "crowded": ["ideas that many rivals already build"], "open": ["problems that nobody here solves yet"]}

3. Run: allnighter save winners .allnighter/winners.json
