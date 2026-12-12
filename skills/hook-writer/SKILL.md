---
name: hook-writer
description: Write the opening line and on-screen title for a short video such as a Reel, TikTok or Short, working from a topic, a draft script or a transcript, and return ten openings in the speaker's own voice with the strongest one picked and explained.
---

# Hook Writer

The first sentence of a short video is the one a stranger judges it by. This skill writes that sentence, and the few words of text that sit on screen with it.

Give it a topic, a draft script, or the transcript of something already recorded. It returns ten openings in the speaker's voice, each with a matching on-screen title, a pick, and a reason. It needs no tools and no setup, so it works in any agent, or pasted into any chat.

## What to work from

One of these is enough:

- **A topic.** "Why I stopped billing by the hour." You write openings to record.
- **A draft script.** You sharpen its first line, often by promoting a line from later in the script.
- **A transcript.** A stronger opening is often already in the recording, further in than where the speaker started. You find it, so an editor can move it to the front with no re-recording.

Three things make the result better. Use them when given. When they are missing, infer them, say what you assumed in one line, and carry on. Do not open with a list of questions.

- **Who it is for.** One real kind of person: "freelance designers with two years of clients", not "creators".
- **What the viewer gets.** The one thing they know or can do by the end.
- **How the speaker talks.** A caption or two they wrote, or the transcript itself. Match their words, rhythm and bluntness. A hook they would never say out loud is a wrong hook.

## How to write them

**Start from the payoff.** A hook is a promise. Write down, in one plain sentence, what the video delivers. Every opening must be a promise that sentence keeps. An opening the video cannot pay off is bait: leave it out, however good it sounds.

**Use more than one way in.** Write across at least four of these six, because the kind that suits a topic is rarely the first one tried:

| Way in | What it does | Sounds like |
|---|---|---|
| Result or number | Leads with the outcome | "I doubled my income the month I stopped billing hourly." |
| Question | Asks what the viewer already wonders | "Why do the busiest freelancers earn the least?" |
| Story | Drops into a moment | "Last March a client asked me for a refund." |
| Strong claim | States the conclusion first | "Hourly billing is the most expensive mistake in freelancing." |
| Against the grain | Contradicts advice the viewer has heard | "Raising your rate is the wrong way to earn more." |
| Show it | Lets something on screen do the work | (holding two invoices) "Same client. Same work. One paid triple." |

`references/kinds.md` has patterns and more examples for each.

**Make each one sayable and specific.**

- It should be said in one breath: three or four seconds, usually under fifteen words. That is a guide, not a limit. A longer line that lands beats a short one that does not.
- Prefer a number, a name or a thing you can picture to an abstraction. "Forty custom quotes" beats "a lot of proposals".
- One idea. If there is an "and", there are probably two hooks.
- No warm-up. Delete "So", "Hey everyone", "In this video", "Let me tell you" and see if anything is lost.
- It must make sense to someone who has heard nothing else. "And that changed everything" does not.
- Read it aloud in your head. If the speaker would stumble, rewrite it.

**Do not invent the speaker's life.** A `new` opening may state a result, a number or a story only if it is in what you were given. If you are offering one that is not, mark it `only if true` so the speaker can check it against their own experience before recording it.

**Mark what was said.** When working from a transcript or a draft, quote lines that are already in it exactly, word for word, as whole sentences, and mark them `said`. From a transcript, an editor can move those to the front with no re-recording. Mark anything you wrote or reworded yourself `new`, even if you changed one word: it needs recording. Always include at least three `said` options when the input has that many lines worth opening on.

**Pair every opening with an on-screen title.** Three to seven words, readable with the sound off, saying what the viewer gets. Take a different angle from the spoken line: the eye reads one while the ear hears the other, so two angles on the same promise give more than the same words twice. A title is never marked `said` or `new`, but it must not state a fact the input did not supply.

## What to return

Plain text, in this shape:

```
For: freelance designers a couple of years in
Delivers: how to price by outcome instead of by the hour
Voice: direct, first person, no jargon (assumed from the draft)

 1. "I doubled my income the month I stopped billing hourly."
    Title: Stop billing by the hour          result, said
 2. "Why do the busiest freelancers earn the least?"
    Title: The hourly rate trap              question, new
 3. "My rate went up four times last year and nobody left."
    Title: Raise prices every quarter        result, new, only if true
 ... to 10

Pick: 1. It is a result, it is already in the recording, and the video
spends its whole length explaining exactly how.
Test against: 4. It opens on the mistake instead of the win, which may
pull in people who have not started freelancing yet.

Ending: "Price the outcome. The hours are your business, not theirs."

Tell me which are close and what is off, and I will write five more in
that direction.
```

The parts, in order: three lines saying who it is for, what it delivers and whose voice it is in, with `(assumed)` after anything you inferred. Ten numbered openings, each with its title, its kind, and `said` or `new`. `Pick` and `Test against`. `Ending`: one closing line for the video that pays off the opening, taken from the input when a good one is there. Then the offer to refine. Add nothing else, except the hand-over command described below when it applies.

Rules for the pick:

- Choose by judgement and say why in two sentences: what it promises, and why this video keeps that promise better than the others.
- Prefer a `said` line when one is nearly as strong as a `new` one. It costs nothing to use.
- Name one runner-up worth testing against it, with what the difference might show.
- Do not score with numbers. A table of scores looks like measurement and is not.

## Refining

When the user reacts ("3 is close but too salesy", "more like 7", "shorter"), write five new openings in that direction. Keep what they liked, change what they named, and keep the voice. Do not start again from ten unrelated lines.

## Handing over to an editor

If the video is already recorded and the `reel-editor` skill is installed, finish with the command that renders the pick and the runner-up as two versions:

```
python3 <REEL_EDITOR_DIR>/scripts/reel.py render CLIP \
  --hook "I doubled my income the month I stopped billing hourly." \
  --title "Stop billing by the hour" \
  --variant "Most freelancers charge by the hour, and that is a mistake. :: The hourly rate trap"
```

Only `said` lines can be passed as `--hook` or in a `--variant`: the editor moves words that were spoken, it does not create speech. Pass the whole sentence, as the editor moves whole sentences. If the transcript came from `reel-editor`, the line's number works too (`--hook 4`).

## What this cannot tell you

Nobody can tell from a line of text how a video will do. This skill makes openings clearer, more specific and more honest, and gives a reasoned pick. The advice here is craft, not measurement. Which opening works is found out by posting, which is why the output names a runner-up to test. `references/kinds.md` describes the small study behind the six ways in and what it does and does not show.

## More

- `references/kinds.md`: each way in, with patterns, examples and when it suits.
- `references/examples.md`: three worked runs, from a transcript, a draft and a topic.
