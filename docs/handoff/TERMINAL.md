# Feature: the agent's real terminal inside the page

The owner asked: "also can we show the terminal running claude code and antigravity on frontned?"

Tested on 29 December with the real programs (`terminal/`, picture `terminal/2.png`): Claude Code and Antigravity draw correctly, colours and symbols
are right, and keys arrive. No prompt was sent, so it cost no tokens.

## How
- A web page can't start a program, so the server does. On Windows, `pywinpty` (MIT, one small package, 7 MB) gives a program a real terminal.
  On macOS and Linux, Python's own `pty` does the same, not tested.
- `xterm.js` (MIT, one file of 0.5 MB, copied into static/) draws the terminal. Nothing is loaded from the internet.
- One WebSocket for each terminal carries the text both ways.

## Must have
- **Only our own page may connect.** The server compares the `Origin` header with its own address, and refuses everything else. Tested: another website and
  another port are refused. A terminal can do everything that the person can, so this is the most important line.
- Closing the page's terminal, or the app, ends the program and everything it started. Reloading the page must not lose a conversation: keep the program
  alive for a while and send the last screen again.
- Only the three known agents can be started, never a command from the page.
- Windows without `pywinpty`: fall back to the window of its own, as today.

## Where
"Do it with me", "Open" and "Open its conversation" then open inside the page, beside the plan, instead of in a separate window. A small button keeps the
separate window for those who like it. "Do this step" stays as it is: it runs without a terminal and shows its lines.
