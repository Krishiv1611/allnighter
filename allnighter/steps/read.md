STEP: Read the hackathon.

1. If the user hasn't given links, ask for the hackathon's page, rules and any PDF. Then run: allnighter read <links or files>
2. Read the files that the command marks with READ. In the ones marked ONLY SEARCH, just search for words such as must, eligible, disqualif and deadline. If a page was blocked or almost empty, open it in your browser tool, or ask the user to save it as a file.
3. Write .allnighter/brief.json. Copy each quote exactly, because Python checks it against the sources.

{"name": "the hackathon's name as people write it, without its edition or sponsor", "organiser": "one name, such as Microsoft", "sources": ["https://..."], "tags": ["official hashtag or GitHub topic, if any"],
 "begins": "2027-01-30T18:00:00+05:30", "deadline": "2027-01-31T17:00:00+05:30", "deadline_quote": "exact words",
 "criteria": [{"name": "Impact", "weight": 30, "means": "in at most 20 words", "quote": "exact words"}],
 "must": ["every requirement that can disqualify us, one each: public repository, sponsor's API, video under 3 minutes, ..."],
 "sponsor_tools": ["..."], "tracks": ["name: prize"], "frontend": true, "video_seconds": 180,
 "judging": "how judges see projects: only the video, a live pitch (how many minutes, and for questions), a jury at our table, ...",
 "form_fields": ["every field of the submission form that the pages name"],
 "old_code": "what the rules say about code written before the start", "ai_use": "what they say about AI tools: allowed, must be named, limits",
 "people": [{"title": "what only a person can do before the end, such as: everyone registers", "until": "Sat 30 Jan, 18:00, or empty"}], "ai_judges": "yes, no or unknown", "target": 3}

If the rules give no weights, use 1 for each. A quote for a criterion must contain its weight. The draft of our entry and the upload of the video needn't be in "people", because Allnighter adds them. "frontend" is true if judges will see a user interface.

4. Run: allnighter save brief .allnighter/brief.json
Then tell the user the deadline in their own time and anything unusual in the rules, such as limits on old code.
