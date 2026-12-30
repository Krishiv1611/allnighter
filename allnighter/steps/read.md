STEP: Read the hackathon.

1. If the user hasn't given links, ask for the hackathon's page, rules and any PDF. Ask two more things in the same message, and save the answers in their own words:
   - Does the team have an idea or a project already? allnighter adopt "..."
   - What does the team know well, and who could try the project this week? allnighter about "..."
   Then run: allnighter read <links or files>
2. Read the files that the command marks with READ. In the ones marked ONLY SEARCH, just search for words such as must, eligible, disqualif and deadline. If a page was blocked or almost empty, open it in your browser tool, or ask the user to save it as a file.
3. Write .allnighter/brief.json. Copy each quote exactly, because Python checks it against the sources.

{"name": "the hackathon's name as people write it, without its edition or sponsor", "organiser": "one name, such as Microsoft", "sources": ["https://..."], "tags": ["official hashtag or GitHub topic, if any"],
 "begins": "2027-01-30T18:00:00+05:30", "deadline": "2027-01-31T17:00:00+05:30", "deadline_quote": "exact words",
 "criteria": [{"name": "Impact", "weight": 30, "means": "in at most 20 words", "quote": "exact words"}],
 "must": ["every requirement that can disqualify us, one each: public repository, sponsor's API, video under 3 minutes, ..."],
 "sponsors": [{"tool": "the exact product, such as Gemini API", "counts": "must, criterion, prize or no", "why": "the name of the criterion or prize, or the rule", "credits": "what we get, for whom and until when, or empty", "claim": "the link where a person gets them"}],
 "tracks": ["name: prize"], "frontend": true, "video_seconds": 180, "video_seconds_min": 0, "video_voice": "what the rules say about the voice, such as: no AI voice, or empty",
 "judging": "how judges see projects: only the video, a live pitch (how many minutes, and for questions), a jury at our table, ...",
 "judges": ["each named judge with their role, as the page writes it, or leave this empty"],
 "form_fields": ["every field of the submission form that the pages name"],
 "hand_ins": [{"what": "each file or form with a date of its own, and each file that the end wants beside code and video, such as: Slides for round 1", "until": "2027-01-20T23:59:00+05:30, or empty for the deadline", "form": "pdf, pptx, slides, docx, notebook, link or form", "most_pages": 10, "parts": "what must be in it, in which order, and the link to a template"}],
 "team_size": [1, 4], "who_may_enter": "every condition for people: country, age, student, new members, a mentor, or leave it empty",
 "final": {"when": "2027-02-10T10:00:00+05:30", "how": "a live round after the deadline: minutes, questions, place. Leave it out if there is none"},
 "old_code": "what the rules say about code written before the start", "ai_use": "what they say about AI tools: allowed, must be named, limits",
 "people": [{"title": "start with a verb and say how long it takes, such as: Register every member (5 min)", "until": "2027-01-30T18:00:00+05:30, or empty"}], "ai_judges": "yes, no or unknown"}

"deadline" is the moment when the product must be handed in. Rounds before it belong into "hand_ins", and a live round after it into "final". If only an idea is due now and the product comes in a later round, name the later one as "deadline" and the idea as a hand-in. If two pages contradict each other, take the stricter one, and add a task for a person to ask the organisers.
If the rules give no weights, use 1 for each. A quote for a criterion must contain its weight. The draft of our entry and the upload of the video needn't be in "people", because Allnighter adds them, and so are the credits. What only winners must do doesn't belong there either, so tell the user about it at the end. "frontend" is true if judges will see a user interface.

"sponsors" decides what we build, so look for every sponsor, partner and resource page, also for free credits, coupon codes and trial keys. "counts" is "must" if the rules demand the tool, "criterion" if judges score its use, "prize" if it has its own prize, and "no" if it is only offered.

4. Run: allnighter save brief .allnighter/brief.json
Then tell the user the deadline in their own time and anything unusual in the rules, such as limits on old code. Name the sponsors whose use counts, and the credits that somebody should ask for today.
