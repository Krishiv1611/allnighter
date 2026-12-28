STEP: Learn who we are up against, and what wins here.

The idea will be built on what you find here, so be thorough. A missed rival with the same idea can cost us everything.

1. Find rivals. The scan reads the organiser's lists and searches every spelling of the name by itself, without tokens. Add 3 to 5 short searches for the most likely ideas:
   allnighter scan "voice triage agent" "pull request reviewer" ...
   Read what it says about how complete the result is. Most teams never mention the hackathon on GitHub, so if it knows no list of entries, find more with your web search:
   - the gallery, showcase or repository where teams hand in. Add it: allnighter scan --from <link>
   - single entries: the hackathon's name with "project", "demo", "built for" or "team", also on devpost.com, YouTube, LinkedIn, X and Reddit. At most 6 searches. Write what you found to .allnighter/entries.txt, one in each line: name | link, best to its code | what it does. Then run: allnighter scan --from .allnighter/entries.txt
   Only write entries that you saw in a search result or on a page. If a site blocks you, don't try to get around it. Ask the user to paste the gallery into the app, on the page Research.
2. Find earlier winners with your web search: this hackathon's past editions, the same organiser or sponsor, and 2 or 3 large recent hackathons with the same theme. Take 8 to 15 winners. If a sponsor's tool counts here, find 3 or more winners of that sponsor's prizes too, and what they did with the tool. Prefer the organiser's own announcement. If a site blocks you, use another source.
3. Write .allnighter/winners.json:

{"projects": [{"name": "...", "event": "...", "prize": "...", "what": "at most 15 words", "why": "the stated reason, or unknown", "source": "https://..."}],
 "lessons": ["at most 6 patterns that you can see in these winners, each with an example"],
 "crowded": ["ideas that many rivals already build"], "open": ["problems that nobody here solves yet"]}

4. Run: allnighter save winners .allnighter/winners.json
