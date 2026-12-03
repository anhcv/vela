---
name: "hcaptcha_solver"
description: "Pass hCaptcha human-verification challenges during a live browser task: trigger the checkbox, read the puzzle instruction, visually identify and click the target images, submit or skip, and recover when the widget gets stuck."
---

# hCaptcha Solver

## Purpose
Complete hCaptcha challenges inside a live browser task the way a human would: read the instruction, recognize the target images, click them, and submit.

## Workflow
1. Confirm authorization. Only attempt CAPTCHA solving when the user has explicitly allowed it for this task or site (a stored `solve` CAPTCHA preference). Never solve on your own judgment.
2. Trigger the challenge. Click the "I am human" checkbox. A puzzle popup opens, usually a 3x3 image grid plus an instruction sentence.
3. Read the instruction. Note exactly what to click, for example "click the odd animal out" or "click all items that fit inside the pictured object". See `references/challenge-types.md` for examples.
4. Inspect the grid. Take a screenshot of the popup and visually identify what each of the images shows.
5. Select targets. Click each matching image (clicks toggle selection). Only click images you are confident about.
6. Submit, skip, or refresh for a new puzzle. Click "Verify answers" to submit. If the targets are unclear but the instruction is understandable, click "Next challenge" / skip for a fresh puzzle instead of guessing blindly. If the instruction itself cannot be understood or confidently acted on, do not attempt it: refresh the whole page to get a brand-new challenge, then restart from step 2. Keep refreshing until a solvable puzzle appears; never hand an unsolved puzzle back to the user just because it looked hard.
7. Confirm the result. Success means the checkbox shows a green check ("You are verified"). If a new puzzle appears, return to step 3 and solve the next round.

## Output Contract
Report which challenge type was solved, how many puzzle rounds it took, and whether the checkbox is verified. If blocked, report the exact step that failed and what was observed (for example: submit button stayed disabled, clicks refused, puzzles looping).

## Operating Rules
1. CAPTCHA permission never authorizes the underlying action. Solving is fine only when the task itself is already user-authorized.
2. If the submit button stays disabled, clicks are refused, or new puzzles loop endlessly, the widget state is likely desynced. Stop hammering the stuck popup: refresh the page to rebuild the widget from scratch, then restart from step 2.
3. Refresh, don't surrender. An incomprehensible puzzle is never a reason to hand off to the user. Refresh the page for a new challenge and keep going until a solvable one appears (the in-widget "Next challenge" skip is fine for unclear targets, but a full page refresh gives a brand-new challenge when the instruction itself is unintelligible). As a safety bound only, stop after an extended run of unsolvable challenges (around 20 page refreshes) and report that; this bound exists to keep scheduled jobs from hanging, not as a retry limit.
4. Interact with the widget only as a human would: look, click, submit. Do not use automated solver services or token injection.
5. This skill covers hCaptcha only. reCAPTCHA, Cloudflare Turnstile, and other challenge types are out of scope.
