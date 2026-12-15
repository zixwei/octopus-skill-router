# Octopus Skill Router

Give it one task sentence. It understands the task, searches
[Skillpedia](https://zixwei.github.io/Skillpedia/) (17k+ agent skills)
for candidates, labels each candidate's risk, and blocks the
dangerous ones instead of silently routing to them.

## Run

```bash
python3 router.py "帮我做一个落地页"
python3 router.py "build me a landing page"
```

Output: structured JSON (task type, keywords, candidates with risk
verdicts, recommendation) plus a human-readable summary.
See `examples.md` for three runs, including a blocked one.

## How it works

1. **Understand** — classify the task (landing page, data analysis,
   automation, content, deploy, trading, general) and expand it to
   search keywords (Chinese input maps to English index terms).
2. **Search** — score every skill in the Skillpedia public static
   index (`/api/index.json`, cached locally after first fetch)
   against the keywords.
3. **Risk gate** — label each candidate by content signals:
   spend money / delete data / handle credentials / execute trades
   are **blocked**; execute code / publish externally are **warned**.
   The recommendation is the top candidate that is not blocked.

## Disclosure

Built during Fireworks Buildathon week (Dec 2026). Octopus (agent
collaboration platform) and Skillpedia (skill library) are pre-existing
projects by the same team and serve as the disclosed foundation;
the Skill Router in this repository is new work from Buildathon week.
