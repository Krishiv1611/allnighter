STEP: Hunt for everybody who takes part.

You lead this search and decide who is a rival. Python only reads in bulk for you. Most teams never write the hackathon's name on GitHub, so think like them: what would I have written, used or copied? A missed rival with the same idea can cost us everything.

If GitHub asks you to sign in, your sandbox hides the user's sign-in. Ask the user to let you run these commands outside of it. If nobody is there, stop and say so.

1. Run: allnighter scan
   Leave this out if NOW says that a scan ran in the last hour. It reads the organiser's lists, searches every spelling of the name, and takes its first clues from the rules.
2. Open the READMEs of 5 different entries that it found: gh repo view <owner/name>. Look for what entries share and other projects don't:
   the sponsor's package, web address, model or endpoint, the name of its key such as ACME_API_KEY, headings and questions from the submission form, a track, prize, city or school, the event's page, a hashtag or short name, words in another language, typical ideas for this theme.
3. Try such words, up to 8 at once. "+" means that a project must name both:
   allnighter scan --try "acme-sdk" "acme + vercel" "best use of acme"
   For each one you see how many projects name it since the start and before it, how many aren't on our list, and examples. A good clue became much more common, and its examples are entries. If strangers come along, add a second word. If nothing comes, use fewer or other words.
4. Keep the good ones: allnighter scan --clue "acme-sdk" "acme + vercel"
   This scans again and can take some minutes, so keep all good clues of a round together. Every later scan uses them without tokens.
5. The new entries teach you new words, so repeat steps 2 to 4. Stop when two rounds together bring fewer than 3 new entries, or after 5 rounds.
6. Look where this search can't:
   - in the code: gh search code "ACME_API_KEY" --limit 60 --json repository --jq ".[].repository.nameWithOwner"
     GitHub allows few of these in a minute. Such projects can be older than the hackathon, so check their dates.
   - for the gallery or showcase where teams hand in: allnighter scan --from <link>
   - with your web search. Many entries have only a video, a website or code on another host, and no GitHub search ever shows them. Combine two of these in each search:
     what they would say: the hackathon's name, the sponsor's tool, "demo", "built for", "I built", and one typical idea for this theme at a time, such as a kitchen helper or a job interview
     where they would say it: YouTube, Devpost, GitLab, Hugging Face, Vercel and Netlify pages, LinkedIn, X, Reddit, dev.to, Medium
     Go on until 6 searches in a row bring no new entry, or after 40. Your session can be cut off, so add what you found after every 10 searches. Open what looks like an entry, and check that it belongs to this hackathon and this year.
   Write single entries that you found into .allnighter/entries.txt, one in each line: name | link, best to its code | what it does. Then run: allnighter scan --from .allnighter/entries.txt
   If a list says in which track or category an entry is, add it at the end: name | link | what it does | track: <its name there>. Only who goes for the same prize as we do is a rival, so this decides our place.
   Only write entries that you saw yourself in a search result or on a page. If a site blocks you, don't try to get around it. Ask the user to paste its gallery into the app, on the page Research.
7. Decide about the doubtful ones. The last scan lists those that Python isn't sure about. Read each: gh repo view <owner/name>
   - It takes part: write it into entries.txt, as in step 6.
   - It doesn't, or it's only a list of links, a copy or a sample: allnighter scan --drop <owner/name> <owner/name>
   Leave it as it is if you can't tell. A rival too many costs less than one that we missed.
8. Look for similar projects that don't take part, with 3 to 5 short searches for the most likely ideas: allnighter scan "voice triage agent" "pull request reviewer"
   Any project that has these words somewhere comes along, also a music app. So nothing is saved. Read those that sound close, and keep only what does something similar: allnighter scan --keep <owner/name> <owner/name>
9. Is there a public place where entries must show up, such as a test chain, a package registry, an app store or a leaderboard? Entries without a README or without the hackathon's name stand there too, so compare it with our list. And it shows what no README can claim, such as how many different people take part. Read it for all entries at once with one script, with few requests and pauses, and never behind a sign-in. Save one sentence for each that a judge could check, without times of the day, in .allnighter/facts.json: {"owner/name": "11 different owners run it there", "us": "the same about us"}. Then run: allnighter save facts .allnighter/facts.json
   If there is no such place, go on.
10. Write .allnighter/hunt.json:

{"learned": ["at most 6 things that entries here share, and which clue found the most"], "hidden": "in at most 40 words: which teams we probably still miss, and where a person could look"}

11. Run: allnighter save hunt .allnighter/hunt.json
