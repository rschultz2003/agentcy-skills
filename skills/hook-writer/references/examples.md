# Worked runs

Three runs, one for each starting point. Each shows the input and the full output in the shape `SKILL.md` asks for. The first also shows the hand-over command, because its video is already recorded.

## From a transcript

Input: the transcript of a recorded video, as printed by `reel-editor`.

```
 1  Um, so, hey everyone, welcome back.
 2  Today I want to talk about pricing your freelance work.
 3  Most freelancers charge by the hour, and that is a mistake.
 4  I doubled my income the month I stopped billing hourly.
 5  Here is exactly how I did it.
 6  First, I priced the outcome, not the time.
 7  Second, I offered three packages instead of one quote.
 8  Third, I raised my prices every single quarter.
 9  You do not need more clients.
10  You need better pricing.
```

Output:

```
For: freelancers who bill by the hour
Delivers: three changes that move pricing from hours to outcomes
Voice: plain, first person, short sentences (from the transcript)

 1. "I doubled my income the month I stopped billing hourly."
    Title: Stop billing by the hour          result, said
 2. "Most freelancers charge by the hour, and that is a mistake."
    Title: The hourly rate trap              strong claim, said
 3. "You do not need more clients. You need better pricing."
    Title: Fewer clients, more income        against the grain, said
 4. "Price the outcome, not the time."
    Title: Price the outcome                 strong claim, new
 5. "Why do the busiest freelancers earn the least?"
    Title: Busy and broke                    question, new
 6. "What would you charge if nobody could see your hours?"
    Title: Forget your hourly rate           question, new
 7. "Three packages replaced every custom quote I used to write."
    Title: Three packages, no quotes         result, new
 8. "My rate went up four times last year and nobody left."
    Title: Raise prices every quarter        result, new, only if true
 9. "Hourly billing punishes you for getting faster."
    Title: Why fast freelancers lose         against the grain, new
10. (holding two invoices) "Same client. Same work. One paid triple."
    Title: Same work, triple the invoice     show it, new, only if true

Pick: 1. It is a result, it is already in the recording, and every line
after it explains how, so the promise is kept in full.
Test against: 3. It opens on the idea rather than the outcome, which may
reach people who are not yet sure pricing is their problem.

Ending: "You do not need more clients. You need better pricing."

Tell me which are close and what is off, and I will write five more in
that direction.

To render the pick and the runner-up as two versions:
python3 <REEL_EDITOR_DIR>/scripts/reel.py render CLIP \
  --hook 4 --title "Stop billing by the hour" \
  --variant "9-10 :: Fewer clients, more income"
```

Notes on this run: options 1 to 3 are whole lines of the transcript, word for word, so they are `said`. Option 4 is line 6 with "First," removed, which makes it `new`: one changed word means it has to be recorded. Options 8 and 10 state facts the transcript does not contain (four price rises, an invoice that tripled), so they are marked `only if true`. Lines 9 and 10 of the transcript are the natural ending, so they are suggested as the close even though they also appear as option 3. If option 3 opens the video, pick a different ending. The hand-over command names lines by their number in the transcript: 4 for the pick, 9-10 for the runner-up.

## From a draft script

Input:

```
Hi, I'm Dana and today we're going to look at sourdough. A lot of people
struggle with it. The main thing I learned after two years is that the
starter isn't the problem, the fridge is. Cold dough ferments slower and
tastes better. I leave mine for 36 hours now and it changed my bread.
```

Output:

```
For: home bakers whose sourdough comes out flat or bland
Delivers: a long cold ferment in the fridge fixes flavour, not a new starter
Voice: friendly, practical, a little dry (from the draft)

 1. "The starter isn't the problem, the fridge is."
    Title: Fix your sourdough in the fridge  against the grain, new
 2. "I leave mine for 36 hours now and it changed my bread."
    Title: The 36 hour sourdough             result, said
 3. "Two years of sourdough taught me one thing: use the fridge."
    Title: What two years of bread taught me story, new
 4. "Why does bakery sourdough taste better than yours?"
    Title: The bakery flavour trick          question, new
 5. "Cold dough tastes better. Here's the proof."
    Title: Cold dough, better bread          strong claim, new
 6. (two loaves side by side) "Same flour. Same starter. 36 hours apart."
    Title: One change, two loaves            show it, new, only if true
 7. "Stop feeding your starter and open the fridge."
    Title: Leave the starter alone           against the grain, new
 8. "The best thing I did for my bread was nothing, for 36 hours."
    Title: Do less, bake better              result, new
 9. "What happens if you leave your dough alone for a day and a half?"
    Title: 36 hours in the fridge            question, new
10. "Slow bread is better bread."
    Title: Why slow dough wins               strong claim, new

Pick: 1. It contradicts what a struggling baker already believes, almost
in the draft's own words, and the script answers it in the next two sentences.
Test against: 6. If the two loaves really look different, showing them may
do more than any line.

Ending: "Thirty-six hours. That's the whole trick."

Tell me which are close and what is off, and I will write five more in
that direction.
```

Notes on this run: only option 2 is `said`, because it is the one opening that is a sentence of the draft word for word. Option 1 lifts a clause out of a longer sentence ("The main thing I learned after two years is that the starter isn't the problem, the fridge is"), which changes the sentence, so it is `new`. The draft has only two lines worth opening on, so there are fewer than three `said` options. Option 6 needs two loaves the draft never mentions, so it is marked `only if true`. "Hi, I'm Dana and today we're going to look at sourdough" is warm-up and is not offered as an opening. Nothing is recorded yet, so there is no hand-over command.

## From a topic

Input: "A video for new managers about why their one-to-ones feel pointless."

Output:

```
For: people in their first year of managing a team (assumed)
Delivers: let the report set the agenda, and the meeting starts working (assumed)
Voice: not given, so written plain and conversational

 1. "Your one-to-ones feel pointless because they're your meeting."
    Title: Whose meeting is it?              strong claim, new
 2. "Why does your team have nothing to say in a one-to-one?"
    Title: The silent one-to-one             question, new
 3. "I asked one question and my one-to-ones doubled in length."
    Title: One question for your next 1:1    result, new, only if true
 4. "Stop bringing an agenda to your one-to-ones."
    Title: Drop the agenda                   against the grain, new
 5. "My first report told me our meetings were a waste of time."
    Title: The feedback I needed             story, new, only if true
 6. "If you talk first in a one-to-one, you've already lost it."
    Title: Don't speak first                 strong claim, new
 7. "What would your team talk about if you weren't steering?"
    Title: Let them steer                    question, new
 8. "Status updates are killing your one-to-ones."
    Title: This is not a status meeting      against the grain, new
 9. (calendar on screen) "Thirty minutes. Whose are they?"
    Title: Their thirty minutes              show it, new
10. "The best one-to-one I ever ran, I said almost nothing."
    Title: Say less, manage better           story, new, only if true

Pick: 1. It names the feeling the viewer already has and gives the cause in
the same breath, so the rest of the video only has to show the fix.
Test against: 4. It is an instruction rather than a diagnosis, which may
suit viewers who want something to do on Monday.

Ending: "Next week, ask them what they want to talk about. Then wait."

Tell me which are close and what is off, and I will write five more in
that direction. Paste a caption or two you wrote and I will match your voice.
```

Notes on this run: everything is `new` because nothing is recorded yet. Options 3, 5 and 10 are first-person stories the topic did not supply, so they are marked `only if true`. With no sample of the speaker's voice, the output says so and the closing lines ask for one.
