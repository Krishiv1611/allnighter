STEP: Fix these problems.

For each one:
1. See it fail yourself first, with the same command or steps.
2. Find the real cause. Never hide an error, weaken or delete a test, or change only what the check looks at, such as the steps of the demo.
3. Write a test that fails because of it, if a test can show it. Then repair the cause until it passes.
4. Look for the same mistake in the rest of the code, and repair it there too.

Then run: allnighter check
Commit the repair when it passes.
