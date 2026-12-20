# Memory Import Prompt

Usage for onboarding agents:

1. Display the prompt below to the user verbatim, with the instruction: "Copy the prompt below and paste it into another AI assistant that already has memory of you (e.g., ChatGPT, Claude, Gemini, Grok). Paste its output back here so I can personalize your learning environment without making you answer everything from scratch."
2. Parse the user's pasted output into `state/LEARNER_STATE.md` using the template in `rules/ONBOARDING.md`, then ask only about missing operational details.

## Copy-Pasteable Prompt

```markdown
You are helping me export my learning profile so I can import it into my personal learning workspace (`level-up`). Summarize what you know about me from our past conversations and your stored memory.

Rules:
- Avoid first-person ("I", "my") and second-person ("you", "your") pronouns; refer to me neutrally as "the user".
- Only include verified facts from our history; do not guess or invent details.
- Output ONLY the structured summary below with no intro or outro filler.

Sections:
1. Background & Current Stage: Education, profession, or current academic/career phase.
2. Focus Fields & Goals: Primary fields of study/work, target career goals, and secondary interests/hobbies.
3. Strengths & Learning Style: How the user learns fastest (e.g., analogies, visual diagrams, hands-on drills, theory-first) and proven strengths.
4. Known Skill Gaps & Challenges: Technical/domain weaknesses, study habits, time-management struggles, or blockers the user wants to fix.
5. Tools, Environment & Preferences: Relevant hardware/software workflows, preferred language/tone, and explicit rules the user asked you to follow.
```