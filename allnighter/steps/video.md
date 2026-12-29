STEP: Make the video. You write the story and design the look. Python records the product, speaks, times the captions and builds the file.

1. Write .allnighter/video/story.json. "part" says why a scene is there: hook, demo, feature, evidence, limits or close. "show" and every other field are yours, because your look draws them.

{"voice": "<one of the voices below>", "rate": "+5%", "size": [1920, 1080],
 "scenes": [
  {"part": "hook", "show": "<your own kind>", "say": "...", "<any field>": "..."},
  {"part": "demo", "show": "demo", "steps": [{"click": "..."}], "say": "...", "covers": ["feature name"]},
  {"part": "evidence", "show": "<your own kind>", "number": "6 h", "evidence": "<id>", "say": "..."},
  {"part": "limits", "show": "...", "say": "..."}, {"part": "close", "show": "...", "say": "..."}]}

Python knows three kinds: "demo" records the product, "clip" and "image" use a "file". What a person filmed is in the folder video-clips. A demo's steps are go, click, type (with into), press, see, scroll (pixels) and wait (seconds), and a name can be css=... Add "viewport": [390, 844] to a demo for a phone. The browser has a camera that shows .allnighter/camera.mjpeg again and again, or a test picture without it. Make that file from a real clip of what a user would show: ffmpeg -i clip.mp4 -an -vf scale=640:-2 .allnighter/camera.mjpeg Use "seconds" without "say" for a silent moment. A scene can have its own "voice", if a second person speaks. The user can also read scenes aloud in the app, on the page Video. Vertical is "size": [1080, 1920].

2. Choose the look with the user, or by yourself if nobody is there. No two of our videos should look alike.
   - Like the product: allnighter look. Good when its interface is strong, or design is a criterion.
   - Completely different: allnighter look --different. Good when the product is plain, invisible (a tool, an API) or one of many.
   Then design the file it names. Choose one idea from the subject's own world and carry it through every scene, also the captions and the frame around the product.

3. Choose music that fits the look, or leave it out. Python plays it, so nobody else owns it:
   "music": {"chords": ["Am7", "Fmaj7", "C", "G"], "tempo": 84, "sounds": ["pad", "pluck", "bass", "beat"], "volume": 0.5}
   Chords set the mood: minor is serious, major is bright, sus and maj7 are open. Use 1 to 3 sounds, and never the same mix as in our last video. Your own file works too: {"file": "...", "license": "who allows it"}.
4. Run: allnighter video --preview. It takes seconds. Fix what it reports and what you see. Repeat until each scene is clear when you look at it for one second.
5. Run: allnighter video. Then ask the user to watch .allnighter/video/final.mp4 with sound.

What holds a judge's attention:
- Hook, under 8 seconds: a real person's moment and what changes. No greeting, team or market size.
- Then the product itself, within the first 25 words. More than half of the video shows it working, on the main path, with realistic data.
- The idea's "moment" (see below) works in front of their eyes within the first 30 seconds, because that is what they tell the others later.
- Name each feature and the sponsor's tools plainly once. Name the criteria only if AI judges score it (see below). A person who hears their own score sheet read aloud stops listening.
- Evidence with exact numbers, and what was measured. Copy numbers, never round them up.
- Limits: one honest sentence and what comes next. Then end strongly with the name and address.
- Short spoken sentences. The voice explains, the picture shows. They don't repeat each other.
- Vary the rhythm: short scenes, one longer demo, one quiet moment.

Python refuses missing proof, missing files and too many seconds. It also warns about weak storytelling. If you break such a rule for a good reason, write it in the story as "on_purpose".
If less than 2 hours are left, "look": "plain" needs no design.
