STEP: Learn what wins here, and who decides.

The idea will be built on what you find here, so be thorough.

1. Find earlier winners with your web search: this hackathon's past editions, the same organiser or sponsor, and 2 or 3 large recent hackathons with the same theme. Take 8 to 15 winners. If a sponsor's tool counts here, find 3 or more winners of that sponsor's prizes too, and what they did with the tool. Prefer the organiser's own announcement. If a site blocks you, use another source.
2. Find out who judges. People fill in the criteria, so the criteria are only half of it.
   - Who are they? Look at the hackathon's pages, its posts and past editions. For each, at most 8: their work, and what their talks, articles, products or earlier choices show that they value. If nobody is named, describe the kind of person that judged earlier editions, and say that it's a guess.
   - How do they judge? Who sees which part (the form, the video, a live demo, the code), for how long, in how many rounds, and does an AI choose first? Say what the pages say, and what you only assume.
   - Would they know the problem from their own work? What do they see too often, and what would make them stop, smile or doubt?
   Use only what they publish about their work. Nothing about their private life, and never contact them.
3. Write .allnighter/winners.json:

{"projects": [{"name": "...", "event": "...", "prize": "...", "what": "at most 15 words", "why": "the stated reason, or unknown", "source": "https://..."}],
 "lessons": ["at most 6 patterns that you can see in these winners, each with an example"],
 "judges": {"how": "who sees what, for how long, in which rounds, and which part of this is a guess, at most 50 words",
  "people": [{"who": "a name, or a kind of person", "work": "job and field, at most 10 words", "cares": "what they value, seen where, at most 20 words", "source": "https://... or empty"}],
  "notice": ["at most 5 things that these people reward, doubt or are tired of, each with its reason"]},
 "crowded": ["ideas that many rivals already build"], "open": ["problems that nobody here solves yet"]}

4. Run: allnighter save winners .allnighter/winners.json
