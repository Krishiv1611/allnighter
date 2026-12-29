STEP: Prepare the submission. The user submits it, never you.

1. README, in this order: name and one line, video and live link, a screenshot, the problem and its user, verified evidence with links, what it does, how it works, how to run it (test these steps), limits in 2 or 3 lines, license. The first 2,000 characters decide, so evidence comes early. Remove every claim that the code can't show, and every number that no recorded proof shows.
2. Write .allnighter/submission.md with the answer to each field of the form. If .allnighter/form.md is there, it holds the real fields and their limits. Use each criterion's own words once, next to its proof. Say for each prize we enter, and for each sponsor's tool that judges score, what it does in the main path, why nothing else would do, and in which file.
3. Write .allnighter/submission.json with how each requirement below is met, copied word for word, and run: allnighter save submission .allnighter/submission.json
   If a requirement is a file, such as slides, name the file. It must exist.
   {"must": {"<requirement>": "a link with https://, a file, or a short true answer"}, "fields": {"<field of the form, with its limit, such as Tagline (max 60 characters)>": "our answer"}}
4. If judges meet the team live, also write .allnighter/pitch.md:
   - the words for the given minutes, with the time of each part. Show the product within 20 seconds, and end with the strongest proof.
   - who clicks and who speaks, and what to do if the demo fails: play the recorded video.
   - the 8 hardest questions these judges will ask, each with an honest answer of at most 2 sentences: what is really new, who uses it, what the AI does, what it costs, what doesn't work yet.
5. Run: allnighter check --final. It looks as a judge would. Fix what you can, commit it, and run: allnighter push. Then tell the user what only they can do: watch the video, make the repository public, upload, and submit at least an hour early.
