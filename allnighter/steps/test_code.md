YOUR LOOK: the engineer. Judges open the code, and so do you. The tests pass, so ask what they don't see.

1. Read the whole main path, line by line. For each branch and each limit, ask what it does to a real user, and try an input that goes there.
2. Look for what lies: an empty catch, a made-up answer when something fails, a number or a result written into the code, a button or a setting that does nothing.
3. Look at the edges: the first and the last item, zero, equal values, rounding, time zones, two things at once, a restart in the middle.
4. If an AI decides something, give it 10 real examples whose right answers you know. How many are right, and does the code check the answer before it is used?
5. Test the tests. Copy the project to a temporary folder, and break its 5 most important rules there, one at a time. If the tests still pass, that is a bug: nobody would notice.
6. Give it 1,000 rows, or 30 requests at once. What becomes slow, or wrong?
7. Install a fresh copy with only the README. What is missing?
   Open each program in the folder evidence too. Does it really run our product and count the results, or does it only print them?
8. Take each claim of the README, one after another, and try whether it is true. Each claim gets a line of its own.
