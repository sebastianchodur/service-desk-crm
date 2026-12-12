# P8 Sales call coaching

**Zhrnutie po slovensky:** Prototyp hodnotenia obchodných hovorov, postavený ako samostatná sekcia „Obchodné hovory“ v CRM z projektu P7. Obchodník zavolá zákazníkovi, prepis hovoru ohodnotí Claude (alebo sada pravidiel bez AI) v šiestich častiach, obchodník dostane spätnú väzbu ako tiket a vedúci obchodu vidí v profile každého z piatich obchodníkov skóre 0 až 100. Hodnotí sa priebeh hovoru, nie jeho výsledok, každý bod má citát z hovoru a pri malom počte obchodov sa úspešnosť ťahá k priemeru tímu. Prepisy sú vymyslené, skutočný hovor a prepis z nahrávky prototyp nerieši.

## The flow

1. A rep finishes a sales call. In the demo, **Simulovať obchodný hovor** creates an outbound call to one of the rep's companies with a generated transcript.
2. The transcript is reviewed: six parts, each 0 to 5, each with a quote from the rep and one sentence why.
3. The rep receives the review as a ticket in the sales department (category *Spätná väzba k hovoru*), assigned to them, with what went well, what to work on next time and the score per part.
4. The sales lead sees the rep's profile: overall score, call quality, deal results, the average per part over the last 10 calls, what is repeatedly strong or weak, and every reviewed call with a short note for coaching.
5. A call under 60 creates a coaching task for the lead. Every review also emits the webhook event `call.reviewed`, so n8n or another system can react.

## Rubric

| Part | Weight | 5 points means |
|---|---|---|
| Opening | 10 % | Name and company, the reason for the call, and a check that the customer has time. |
| Discovery | 25 % | Open questions (how many, how, what bothers you), listening, and a summary of the needs. |
| Value for the customer | 20 % | The offer is tied to what the customer said, as a benefit, not a list of features. |
| Objection handling | 15 % | Accepts the objection, asks what is behind it, answers the real reason. A discount is not the first answer. |
| Agreed next step | 20 % | A concrete step with a day or time, confirmed by the customer. |
| Talk ratio | 10 % | The customer gets room to talk. |

**Call score** = weighted average of the parts that could be judged, scaled to 100. When the customer raised no objection, objection handling is *not judged* and its weight is spread over the other parts, so a rep never loses points for something the call gave no chance to show.

**Rep score** = 70 % call quality (average of the reviews from the last 90 days) + 30 % results. Results use the win rate of closed deals, shrunk toward the team's win rate as if the rep had four more deals at the team rate: with 1 won and 0 lost, the raw rate is 100 % but the results score is 60 when the team wins half its deals.

## Fairness rules

- The call is judged, not the outcome: a lost deal can be a well-run call, a won deal a lucky one.
- Every score needs evidence: a quote from the transcript.
- Accent, dialect, grammar and speaking style are not judged.
- One rubric for everyone, including the sales lead.
- The rep sees their own reviews and profile; the note for the lead and the other profiles are visible only to the sales lead, managers and admins.

## Engines

| Engine | When | How |
|---|---|---|
| Rules | default, the demo data, and any Claude error | Text checks a person can read: open questions before the offer, a summary sentence, benefit phrases tied to the customer, empathy plus a question after an objection, a day or time in the last sentence, the rep's share of words. |
| Claude | `CRM_AI_ENABLED=1` and an API key | `claude-opus-5-5`, `effort: medium`, structured output validated by Pydantic, the rubric and fairness rules in the system prompt, server-side fallback on refusals. |

The rules are deliberately simple. They work on the generated transcripts and give the same result every time, but real calls need the model: people raise objections in ways no keyword list covers. A labelled eval for the Claude reviewer, like the triage eval in P7, is the next step and needs a paid run.

## Demo data

Each of the five sales people has a skill profile: balanced, good at questions but weak at closing, talks too much and asks little, average, and one who improves call by call. A transcript is built from good, partial or poor versions of each part of a call, chosen by the profile, in four situations (first call for a new site, contract extension, renewal against a cheaper competitor, follow-up after a demo). The reviewer sees only the finished text. Each person starts with 8 reviewed calls from the last 60 days.

## Files

| File | What |
|---|---|
| `backend/src/crm/coaching.py` | rubric, call score, rep score, rules engine, Claude engine, feedback text |
| `backend/src/crm/coaching_data.py` | situations, skill profiles, transcript builder |
| `backend/src/crm/api/coaching.py` | reps, profile, review detail, simulate a call, feedback ticket, coaching task |
| `backend/tests/test_coaching.py` | 13 tests |
| `frontend/src/pages/Coaching.tsx` | overview, profile, review |

## Not in the prototype

Speech-to-text from a real recording, a real phone line, calibration of the rubric with a sales manager on real calls, and a measured eval of the Claude reviewer.
