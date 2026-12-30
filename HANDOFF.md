# Handoff: the new interface

For Krishiv, 30 December 2026. Branch: `github-look`, made from version 0.9.0. `main` and the release 0.9.0 are untouched.

## In one minute

The whole interface is being rebuilt: calm pages with one main button each, tabs on top, bright colours, and a chat that shows what the agent does live.
**All pages are built and open without errors in the browser. The test suite isn't green yet, and nobody has tried every function by hand.** Don't merge or release it before that.

What was asked for:
- As easy as GitHub, but not a copy of it.
- Tabs horizontal and on top, no menu on the left.
- No "blast of options": one main button for each page, the rest behind "⋯".
- A chat with features like Claude Code.
- Bright colours. Light is the default, dark is a choice.

The design and its reasons: [docs/superpowers/specs/2026-12-30-new-interface-design.md](docs/superpowers/specs/2026-12-30-new-interface-design.md).
The approved demo: open [docs/sample/demo/demo.html](docs/sample/demo/demo.html) in a browser. Its data is invented.

## State of each part

| Part | State |
|---|---|
| Frame: tabs, menus, dialogs, light and dark | Done |
| Overview, Autopilot, first use | Built and reported as done |
| Tasks, with a task opening beside the list | Built and reported as done |
| Chat: live steps, changes, `/` commands, `@` files, "Plan first", Undo | Built. The work was stopped just before its last check |
| Rules, Research, Idea | Built. Stopped before its own tests and last check |
| Tests, Proof, Rank, Video, Entry | Built. Stopped before its own tests and last check |
| People, Agents, Activity, Settings, first page of the Windows app | Built. Stopped before its own tests and last check |

"Stopped" means that the page looks finished, but a function may be missing or not connected. Compare with version 0.9.0.

## What to do next, in this order

1. Run the tests (below), and repair what fails. Many tests still look for old texts, ids or places. Adapt those, but keep what each test protects.
   Known: a link on Rules to "who judges" is gone and a test wants it, and the walk from the idea to a finished task stops at the button "Vote" on Idea.
2. Try each page by hand on a computer and a phone, light and dark, with the keyboard. Not looked at yet: Autopilot paused, waiting or finishing, no agent installed, very long texts, a new project that must join a team, and everything after the deadline.
3. Try the chat with a real Claude Code and a real Codex. So far only the stand-in agents of the sample were used. Antigravity prints nothing before it ends, so it can't show live steps.
4. Check that nothing got lost against 0.9.0.
5. Update the docs: the texts about pages in `README.md` and `docs/HOW_IT_WORKS.md`, and the picture `docs/app.png`, still show the old interface.
6. Delete this file, open a pull request to `main`, then release 0.10.0.

## Where things are

Everything is in `allnighter/static/`. There is no build step.

- `style.css`: colours and all shared parts. Each group of pages has its own small file beside it, such as `tasks.css`.
- `base.js`: shared helpers, such as `openMenu`, `openForm`, `showToast(text, undo)`, `makeBox`, `makeBlank`, `redraw`.
- `pages.js`: the tabs, page heads, and `PAGE_MENUS` (what stands behind "⋯").
- `plan.js`, `rules.js`, `research.js`, `idea.js`, `tasks.js`, `tests.js`, `proof.js`, `rank.js`, `video.js`, `entry.js`, `team.js`, `activity.js`: one file for each page. `job.js` is the bar at the bottom. `talk.js` and `chat.js` are the chat.
- `allnighter/live_steps.py`: reads what an agent does while it works. `allnighter/talk_changes.py`: what a message changed, and a safe Undo.
- `plan/start` with `{"what": "task"}` in `plan_page.py` starts exactly the chosen task.

Rules that keep it calm:
- At most one blue button (`class="main"`) on a page. Rarer things go into `PAGE_MENUS`, forms into a `<dialog>` with `openForm`.
- Colours only from the variables in `style.css`. A state is an icon and a word, never only a colour.
- All scripts share one global scope, so no two functions may have the same name.
- Recorded text goes in with `textContent`, never as HTML.
- Buttons are a verb and an object. Say "step", "task", "agent", "rival", "judges", "submit".

## Run it with a sample hackathon

In Git Bash, from the root of the repository, with the project installed in `.venv`. The sample uses stand-in agents, so it costs no tokens:

```bash
source docs/sample/env.sh
python docs/sample/seed.py
cd docs/sample/work/asha/menu-guard
allnighter open --no-browser --port 8841
```

If `seed.py` was stopped halfway, delete `docs/sample/work` and `docs/sample/home`, and run it again.
Pictures of all pages, in another terminal: `python docs/sample/shots.py 8841 <folder>`, with `--phone` for a phone.

## Tests

```bash
python -m pytest -q -n 6 -p no:cacheprovider
```

It takes several minutes. Never run two at once. On the Windows laptop where this was made, 6 tests failed already in 0.9.0, before any of this:
- `test_evidence_and_checks.py`: `test_checks_find_broken_tests_and_leaked_keys`, `test_a_project_that_strangers_can_use_passes`, `test_what_a_reader_of_the_readme_would_find_broken`
- `test_last_hours.py`: `test_two_good_halves_that_break_together_never_reach_main`, `test_a_working_demo_is_remembered_although_the_license_is_missing`
- `test_push.py`: `test_done_pushes_and_what_stops_it_becomes_the_next_step`

Result of the last full run, with the code of this branch: 1434 passed, 30 failed. 6 of them are the ones above. These 24 are new:

- `test_autopilot_page.py::test_the_page_shows_where_the_tokens_went`
- `test_desktop.py::test_a_click_opens_a_project_and_leads_back`
- `test_live_chat.py::test_steps_hold_no_keys_and_are_not_too_long`
- `test_live_chat.py::test_undo_is_a_commit_if_the_change_was_one`
- `test_page_details.py::test_a_form_shows_why_it_did_not_work`
- `test_page_details.py::test_a_refused_link_shows_the_way_out`
- `test_page_details.py::test_a_tick_means_that_the_stage_is_done`
- `test_page_details.py::test_buttons_that_can_only_fail_are_off`
- `test_page_details.py::test_every_page_says_that_nobody_handed_in_the_entry_until_somebody_did`
- `test_page_details.py::test_nobody_confirms_what_they_cannot_see`
- `test_page_details.py::test_the_app_is_dark_whatever_windows_is_set_to`
- `test_page_details.py::test_the_judges_are_one_click_from_the_rules_and_named_beside_the_idea`
- `test_page_details.py::test_the_link_that_judges_open_is_asked_for_when_the_project_goes_online`
- `test_page_details.py::test_the_next_task_has_a_name_and_says_what_a_teammate_left`
- `test_plan_page.py::test_a_copied_gallery_arrives_without_its_code`
- `test_plan_page.py::test_a_person_can_click_from_the_idea_to_a_finished_task`
- `test_plan_page.py::test_nothing_lies_on_the_buttons_of_what_runs_now`
- `test_plan_page.py::test_putting_it_online_asks_first_and_names_the_keys`
- `test_plan_page.py::test_several_pages_of_a_gallery_arrive_also_after_a_refused_try`
- `test_plan_page.py::test_the_page_says_when_a_button_did_not_work`
- `test_plan_page.py::test_the_page_shows_the_place_with_and_without_the_video`
- `test_plan_page.py::test_the_page_shows_what_the_leaders_have`
- `test_terminal.py::test_the_terminal_in_a_real_browser`
- `test_voices.py::test_a_person_chooses_a_voice_and_reads_a_scene_aloud`

The reasons weren't looked at one by one. Most are tests of pages, so old texts and places are likely, but a real fault is possible. The run and other programs shared the laptop, so a few may only have been too slow.
