> **Unchecked.** The bug reviewer (an AI agent) wrote this report, and nobody has verified it yet. Paths under `playground/` exist only on the laptop where it worked.

# Bug review of Allnighter 0.7.0, handover

Written on 29 December 2026 for somebody who has never seen the work before.
All line numbers are from D:/projects/lobby, branch `premium`, commit `962428e`. The review's changes are `git diff b0c6d43..962428e -- allnighter tests`.

## 1. Where things stand

- **Everything is in commit `962428e`**, which the lead made at the end (I committed nothing myself). It holds 59 changed files of this review: 40 in `allnighter/` and 19 in `tests/`.
  The rest of that commit, in `docs/`, isn't mine. Nothing is half done: each repair is complete.
- **The whole test suite has not run on the final code.** The last complete run gave **1057 passed, 1 failed, 1 warning in 377 s**. After it came the repairs marked "late" below,
  which are all repairs of the page's scripts and three in Python, and 6 new tests. For those I ran only the tests that belong to them, and all passed. The very last change to `idea.js` and `plan.js`
  (who is "you") was only checked for its syntax. So the first thing to do is one complete run:
  `OUT=/tmp/x.txt bash D:/projects/lobby/playground/ux-review/test.sh tests` (about 6 minutes).
- **The one failure is repaired.** `test_a_scan_that_fails_in_an_unexpected_way_does_not_stop_the_step` was wrong itself: its made-up hackathon had one hour left,
  and that late the scan rightly doesn't run. The test now uses 24 hours. `tests/test_find_rivals.py` alone: 47 passed.
- README.md and docs/HOW_IT_WORKS.md were not changed.
- The three commits of Tushar that arrived during the review (`b232e31..b0c6d43`) were read too. I found no serious problem in them. I changed two small things
  in `agent_model.py` (see no. 11). My own repair for "more than 26 ideas" was dropped, because his numbers instead of letters solve it.

## 2. Bugs that were fixed

"Seen fail" means: the test failed for the right reason before the repair. "Late" means: changed after the last complete run of the suite.

### Serious: something never worked, was lost, or blocked people

| # | What a person would have noticed | Where | Test |
| --- | --- | --- | --- |
| 1 | **"Look into it" on the page Research did nothing.** The question vanished without an answer or an error. The page writes it after `--`, and the command ignored everything there. **Late** | hack_commands.py:884 | test_research.py `test_the_question_from_the_page_reaches_the_agent` (seen fail) |
| 2 | **On a new laptop, creating the first repository failed** with "Please tell me who you are", and so would every commit of an agent. A Git that was installed a moment ago knows no name | repository.py:35, desktop.py:157 | test_repository.py `test_a_new_git_learns_who_we_are` (seen fail) |
| 3 | **"This agent has stopped" didn't work for building, testing and looking for ideas.** It said "Nobody is doing this", and the step stayed taken for up to 45 minutes | plan_page.py:354, static/plan.js:537 (the script is **late**) | test_plan_page.py `test_an_agent_that_has_stopped_gives_back_whatever_it_did` (seen fail) |
| 4 | **Closing the app didn't stop agents in the chat or in research.** They could go on for up to 45 minutes, use tokens and change the project. The README promises that closing stops them | plan_page.py:472, web.py:249 | test_plan_page.py `test_closing_the_app_also_stops_the_agents_in_the_chat_and_the_research` (seen fail) |
| 5 | **The exchange with the team ended silently** after one moment in which the database was busy. The page looked fine, but showed old news for ever | web.py:198 | test_plan_page.py `test_a_busy_database_does_not_end_the_exchange_with_the_team` (seen fail) |
| 6 | **A value that was written in the same instant as the one before was lost.** Windows' clock moves in steps of up to 16 ms with Python 3.11 and 3.12. A step that was given back stayed taken, and tokens weren't counted | board.py:34, 62, 71, 129 | test_hackathon.py `test_the_last_value_counts_although_the_clock_stands_still_or_goes_back` (seen fail) |
| 7 | **Time limits didn't work for agents that npm installed** (`claude.cmd`, `codex.cmd`). A limit of 1 second ended after 11 seconds in a trial, so an agent that hangs holds up the whole night | git_tools.py:100, agent_model.py:80, models.py:133 | test_models.py `test_a_time_limit_also_ends_what_the_agents_program_started` (the trial was seen, the test itself was not seen failing) |
| 8 | **A README with `http://localhost:PORT` crashed the last check**, again and again until the night was over. The same in proof, reading pages and quotes | sources.py:36, final_check.py:39, evidence.py:90, own_app.py:37, explore.py:314 | test_evidence_and_checks.py `test_an_address_that_is_none_is_a_plain_problem` (seen fail) |
| 9 | **Hindi, emoji and other signs were saved as nonsense** if an agent sent its JSON through a pipe (`allnighter save tasks -`) on Windows | cli.py:294 | test_cli.py `test_every_language_arrives_through_a_pipe` (seen fail) |
| 10 | **After "Share it with my team", our votes, chat and tokens from before were lost**, and teammates read "Chosen by you" about our choice. They had been saved under the name "me" | people.py:164, team.py:111 | test_team.py `test_what_we_did_before_the_team_stays_ours` (failed first because of a mistake in the test, so not seen failing for the right reason) |

### Medium: wrong, but with a way around it, or rare

| # | What a person would have noticed | Where | Test |
| --- | --- | --- | --- |
| 11 | A long question to Antigravity that failed gave no reason, so a reached limit wasn't recognised and it was asked again. An unusual line in its output could crash the step | agent_model.py:33, 90 | test_models.py `test_the_reason_of_a_failure_is_kept_when_the_question_was_long` (not seen fail) |
| 12 | A step of somebody who was removed from the team stayed locked on GitHub for up to 45 minutes | people.py:134-150 | test_people.py `test_whoever_is_removed_blocks_no_step` (seen fail) |
| 13 | A lock whose push failed was remembered as sent, so nobody else got the step for up to 45 minutes | locks.py:233 | test_locks.py `test_a_lock_that_did_not_reach_github_is_sent_again` (seen fail) |
| 14 | Changing the deadline on the page moved the hackathon's start (by 5.5 hours for India) if the rules gave only a date for the start. With it moved the moment when new features stop | hackathon.py:367-372 | test_plan_page.py `test_a_new_deadline_does_not_move_the_start` (seen fail) |
| 15 | Two quick presses of Enter in the chat sent the wish twice, to two agents. **Late** | static/base.js:94-112 | test_plan_page.py `test_two_quick_presses_of_enter_are_one_message` (seen fail) |
| 16 | Two agents could both hear the same words of a person, or an agent could take a message before it was written, and then it was lost | notes.py:170, talk.py:104-108 | test_talk.py `test_two_agents_that_look_at_the_same_moment_do_not_both_hear_it`, `test_nobody_reads_half_a_message` (seen fail) |
| 17 | After a stopped answer and a new start of the app, the page said for 50 minutes that an agent is on it | talk.py:96, plan_page.py:417 | test_talk.py `test_an_answer_that_was_stopped_does_not_look_like_work_later` (seen fail) |
| 18 | A stopped search stood on every teammate's page for 12 more minutes, and stopping a step hid searches that went on | jobs.py:20, 67; research.py:106 | test_plan_page.py `test_what_was_stopped_is_not_shown_as_busy_and_the_rest_still_is` (seen fail) |
| 19 | The page showed "Not connected" for a moment if news arrived while it was made | board.py:89, plan_page.py:163 | test_plan_page.py `test_news_that_arrive_while_the_page_is_made_do_no_harm` (seen fail) |
| 20 | A hook that started while a role was saved read half a file and lost what its agent did. Windows also refused to replace a file that somebody had open | settings.py:28, team_sync.py:44, room_state.py:28, models.py:88 | test_setup.py `test_nobody_reads_half_of_the_settings`, `test_a_file_that_somebody_reads_right_now_is_written_a_moment_later` (seen fail) |
| 21 | Antigravity repeats its request with each call. If a password was in it, each repeat became a new task | hook.py:47 | test_hook.py `test_a_request_with_a_password_in_it_is_saved_once_too` (seen fail) |
| 22 | Of two pages that differ only after the `?`, the second replaced the first, so rules could be missing | sources.py:113 | test_find_rivals.py `test_two_pages_that_differ_only_after_the_question_mark_are_both_kept` (seen fail) |
| 23 | After Stop in the middle of a scan, a cut-off file could make every later scan and ranking fail | competitors.py:87 | test_find_rivals.py `test_a_card_that_was_cut_off_is_read_again` (seen fail) |
| 24 | A scan that failed in an unexpected way ended the step that had nothing to do with it, and research beside the work ended for the night | find_rivals.py:546, autopilot.py:342 | test_find_rivals.py `test_a_scan_that_fails_in_an_unexpected_way_does_not_stop_the_step` (seen live as `KeyError: 'pushed'` with the old test data; the line in autopilot.py has no test) |
| 25 | If a file of the last hackathon was in use, the page failed every 4 seconds, and copied the files each time | hackathon.py:230, plan_page.py:164 | test_ideas.py `test_a_file_that_is_in_use_waits_for_the_next_look` (seen fail) |
| 26 | Of several gallery pages that were pasted one after another, only the last kept its links. After a refused try, none did. **Late** | static/plan.js:523-527 | test_plan_page.py `test_several_pages_of_a_gallery_arrive_also_after_a_refused_try` (seen fail) |
| 27 | Opening the Windows app again while the last window still closed: nothing happened, without a reason. **The limit of 90 s is late** | desktop.py:335, 373 | test_desktop.py `test_the_app_opens_again_while_the_last_window_still_closes` (seen fail) |
| 28 | Two quick clicks on Open: "The project didn't open" | desktop.py:43, 136 | test_desktop.py `test_two_clicks_open_a_project_once` (seen fail) |
| 29 | One project with a busy database emptied the whole first page | desktop.py:109 | test_desktop.py `test_one_project_that_cannot_be_read_does_not_hide_the_others` (seen fail) |
| 30 | Keys of Supabase, xAI, GitLab and Google's newer format weren't recognised, so they could be pushed. The format `AQ.` is from my memory, not from a document | secrets_filter.py:20-23 | test_storage.py `test_known_key_formats_are_hidden` (4 new cases, seen fail) |
| 31 | The laptop of a room's host could make us write a `.json` or `.md` file outside of the room's folder | room_client.py:116, room_state.py:84 | test_room_client.py `test_a_handoff_stays_in_its_folder` (seen fail) |

### Small: wrong words, and failures without a word

| # | What a person would have noticed | Where | Test |
| --- | --- | --- | --- |
| 32 | "me the check found: ..." under "Just happened", and "The video is on me's laptop" | plan_page.py:146, 156; static/results.js:251 | test_plan_page.py `test_the_page_says_who_did_it` (seen fail) |
| 33 | "undefined seconds." beside an old video file, after another idea or a teammate's newer video | plan_page.py:173 | test_plan_page.py `test_an_old_file_is_not_shown_as_the_teams_video` (seen fail) |
| 34 | The role menu showed a role that wasn't saved, "Copy all answers" did nothing, forms said "Unexpected token 'I'", and "Not connected" stood there although Allnighter ran. **Late** | static/base.js:30, 43; work.js:127; app.js:47-66; results.js:337 | test_plan_page.py `test_the_page_says_when_a_button_did_not_work` (seen fail) |
| 35 | "Talk to an agent" lay on "Stop" and "Close" of the bar at the bottom, and on the end of pages such as "Open again" on Build. **Late** | static/style.css:126, 489, 492; results.js:339 | test_plan_page.py `test_nothing_lies_on_the_buttons_of_what_runs_now` (seen fail). Pictures: `pics-start/`, `pics-after/` |
| 36 | "could not convert string to float" for wrong hours or tokens | plan_page.py:265 | test_plan_page.py `test_wrong_numbers_are_explained` (seen fail) |
| 37 | A problem with a file gave an error 500 instead of its reason | plan_page.py:508 | test_plan_page.py `test_a_problem_with_a_file_is_explained` (seen fail) |
| 38 | Proof made of spaces was saved. **Late** | evidence.py:120 | test_plan_page.py `test_proof_needs_words_and_a_place` (seen fail) |
| 39 | If an agent answered with one sentence where a list belongs, the advice was three single letters | research.py:62 | test_research.py `test_an_answer_in_another_form_is_read_as_far_as_possible` (seen fail) |

### Fixed without a test (all **late**, except the last one)

- An older answer of the server could take back for a moment what the person had just done: static/app.js:54-57.
- Closing the window of the Windows app now also asks if only a chat or a search is running: static/app.js:94.
- The first page said "Allnighter was closed" after any error, and kept saying it: static/start.js:81-89. "Take off this list" and "Show all projects" failed without a word: start.js:35, plan.js:530.
- "Chosen by asha" and "Votes: asha" now say "you" on Asha's own page: static/idea.js:100, 123; plan.js:173, 375.
- "new tokens used by the loop" also counted the chat, so it now says "new tokens used": static/plan.js:434.
- Two programs that save at the same moment could make a hook fail, so an agent got no note: team_sync.py:137-141.

## 3. Bugs that were found but not fixed

| How bad | What | Where | How to see it |
| --- | --- | --- | --- |
| Medium | **"Everything is ready. Check the submission yourself, then submit it."** is the last line of a night in which testing, ranking, the video and our own jury were all given up. It isn't ready | autopilot.py:404. `night.skip` holds the steps that were given up | `1-bugs/lab/night.log`, from "Round 8" to the end. Seen. Idea: name the steps in `night.skip` instead. One existing test expects the old words (test_evidence_and_checks.py:942) |
| Medium | **A quote whose link is dead is called "Page closed to programs".** Every failed download counts as closed, also a 404 or no internet. So a link that an agent invented looks like a shy website | explore.py:330 (`check_needs`), and the words in static/findings.js and idea.js | From reading the code. In my lab a normal page (example.com) was also marked as closed, and I didn't look into why |
| Small | `allnighter repo` for a new project: if the push is refused, for example because of a key, the team is never invited. The next try goes to `rename` and says "It's called ... already" | repository.py:58-69 | From reading |
| Small | A new name: the team's private repository is renamed first. If renaming the project then fails, only one of them has the new name | repository.py:79-91 | From reading |
| Small | A ranking or a scan that Python does itself renews its lock every 10 minutes, also if a teammate has taken it over meanwhile. Both then believe that they have it | locks.py:145-147 | From reading |
| Small | Stopping one of two searches also hides the newer one on the team's page, until it ends | jobs.py:65-70 | From reading |
| Small | `posts.json`, `lessons.json` and `voices.json` are written directly. If a program is killed in that moment, reading them fails from then on. `settings.write_file` would solve it | rival_lists.py:213, 239; lessons.py:39; voices.py:58 | From reading |
| Small | An edit of Antigravity with a tool other than `write_file` or `edit_file` isn't checked for being outside of the project | agents.py:130, hook.py:72 | From reading. I don't know if it has such a tool |
| Small | If our own video file is gone, the last step says that it is "on your teammate's laptop" | hack_commands.py:384 | From reading |
| Small | If the address of `origin` holds a token, the token goes into the jury's prompt, and so to that agent's company | hack_commands.py:331 | From reading |
| Small | 3.6 days left are "4 days left" for agents and "3 days left" on the page | hackathon.py:479, static/plan.js:45 | From reading |
| None today | Antigravity gets questions with strangers' READMEs in them on its command line. That's safe while it is an `.exe`. As a `.cmd` file, such a text could start another program | agent_model.py (`command.append(question)`), autopilot.py `make_command` | From reading. On this laptop it is `agy.exe` |
| None | A vote for an idea that nobody proposed is saved, and `/api/role` with a list as the agent gives an error 500. Only our own page can send either of them | plan_page.py:446, web.py:151 | `1-bugs/api.py`. Seen |

## 4. UX problems for the next stages

1. After a message is sent, the cursor leaves the chat's text field, so a person has to click again to write more (static/base.js, `document.activeElement.blur()` in `connectForm`).
2. All errors and questions are the browser's own `alert` and `confirm` windows.
3. The bar at the bottom cuts off the reason why a step failed: "Claude Code didn't finish: You've hit your session li...". That is the most important sentence then, and there is no hint what to do next.
4. A chat answer that failed shows the program's raw output, such as lines of a Python error.
5. "Talk to an agent" still lies on whatever is under it while a person scrolls. Only the end of the page and the bar at the bottom are free now.
6. "Not connected. Run: allnighter open" needs a terminal.
7. A product's name in Hindi is refused with "Write a name with letters or digits". It doesn't say that GitHub is the reason (naming.py:36).
8. Design question: "Started" and the line of the time begin when the rules were read, not when the hackathon began. With the test data, a hackathon that began 15 hours ago looks brand new.
9. Design question: Submit has its sticker and says "Answers are ready" while there is no video and the check has a problem. Proof has its sticker with 1 of 2 claims verified.
10. On Build, "Give it to the agents" and "Drop" stand under each other in narrow cards, and the page gets very long with 7 tasks.

## 5. What was reviewed, and how well

**Read line by line, and much of it used or tested:** locks, talk, testing, repository, research, naming, first_place, web, jobs, agent_window, board, plan_page, desktop, people, hook, storage, tasks,
notes, git_tools, team_sync, team_save, hackathon, autopilot, agents, push, team, settings, secrets_filter, safe_files, code_version, evidence, checks, final_check, own_app, and all scripts of the page in `static/`.

**Read once, without looking for every edge:** find_rivals, explore, council, judge, competitors, rival_lists, sources, credits, evidence_plan, hack_commands, models, agent_model, github, team_notes, briefing, adopt,
cli, setup_project, shared_handoff, roles, lessons, proof, proof_kinds, sponsors, starter, video, voices, look, music, browser, browse, fresh_eyes, all `room_*`, pull_request, handoff, index.html, start.html, style.css.
Of the steps' texts: talk, SKILL, test, jury, repair, name, improve and the change in hunt.

**Not read:** `looks/` with engine.js, the other texts in `steps/`, `installer/` (only the first half of build.py), start of the setup, stickers.svg, voices.json.

**Used, always with stand-in agents:**
- In a real Chrome: all 12 pages were loaded without an error in the console. I looked at the pictures of Tonight, Idea, Build and Submit, and at the chat. There I also used the chat, the role menu and the copy button.
- Through the same addresses that the buttons use, without a browser: a step that works, a step that reaches its limit in the middle, a chat alone and beside a step, research, stopping a research, the page of a second member meanwhile,
  and strange input (empty, HTML, quotes, `%PATH%`, Hindi, emoji). HTML stood on the pages as plain text, and nothing broke out of a command line.
- In a terminal: a night of 18 rounds.

**Looked fine, from reading and from the tests that exist:** two laptops that ask for the same step, clocks that differ, other websites that press buttons or read data, the fixed list of commands that a button can start, paths of files that the page may load.

**Not tried at all:** real Claude Code, Codex or Antigravity, the real GitHub, the real Windows app with its window, the first page by hand, "Do it with me", opening a conversation, recording a voice, making a video,
the modes `crash` and `limit-at-once`, three pages at once, macOS and Linux. Pictures for the phone were taken but not looked at, and dark mode wasn't tried.

## 6. What I wanted to do next, in this order

1. One complete run of the tests on the final code.
2. Repair the two medium ones in section 3: "Everything is ready", and dead links that are called closed.
3. Press "This agent has stopped" in the browser with two laptops, while a teammate tests, builds and looks for ideas. Only the server's side has a test.
4. Close the real Windows app while an agent answers in the chat, and look if any `claude` is left. Then open it again at once.
5. "Do it with me" and "Open its conversation" with an agent from npm (`.cmd`).
6. The modes `crash` and `limit-at-once`, and what the page says afterwards.
7. A person who begins alone and shares later, with two real folders (no. 10), and a teammate who is removed while their agent works.
8. The parts that nobody read: `looks/engine.js`, the other step texts, the installer.
9. The page on a phone and in dark mode.

## 7. The lab, to repeat any of this

Everything is in `D:/projects/lobby/playground/premium/1-bugs/`. Git ignores this folder, so it exists only on this laptop. No program of mine is running any more.

- `bash lab/reset.sh asha ravi` makes fresh laptops and opens their pages on ports 8851 and 8852, with stand-in agents only. `bash lab/page.sh stop 8851` ends one.
- `lab/bin/stand_in.py` is the stand-in of the brief, and it can also answer in the chat and do research. `lab/bin/mode.txt` and `pause.txt` steer it.
- `api.py <port> <path> <json>` presses a button without a browser, `peek.py <port> step job talk ...` shows what the page gets, `press1.py` and `overlap.py` do it in Chrome. Run them with `../../ux-review/tools/Scripts/python.exe`.
- `tools/t.sh <test files>` runs tests. `tools/t*.py` and `tools/f*.py` only wrote the changes, and must not be run again.
- I changed one line in `playground/premium/seed.py`: its rivals lacked fields that every real scan saves, so each step failed at once. `playground/premium/work` holds leftovers of my tries, so make it new before you use it.
