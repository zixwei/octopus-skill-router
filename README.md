# Octopus Skill Router

Give it one task sentence. It understands the task, searches
[Skillpedia](https://zixwei.github.io/Skillpedia/) (17k+ agent skills)
for candidates and labels each candidate's risk. Money/trade skills
are not banned — AI spending is a trend — they carry a strong warning
and pass only after three explicit confirmations. Truly dangerous
ones (delete data, raw credentials, insider/illegal) stay blocked.
Nothing risky is silently routed.

## Run

```bash
python3 router.py "帮我做一个落地页"
python3 router.py "build me a landing page"
```

Output: structured JSON (task type, keywords, candidates each with
`action`: `ok` / `warn` / `strong-warning` / `block`, recommendation,
`pending_confirmation`) plus a human-readable summary.
See `examples.md` for three runs, including strong-warning and
blocked candidates.

## How it works

1. **Understand** — with a Fireworks Nexus key set, **Nexus Auto**
   (model `auto` on Fireworks' OpenAI-compatible endpoint) classifies
   the task and expands it to English search keywords; the output
   records which model Nexus routed to (`nexus.served_by`) and the
   latency as usage evidence. Without a key, local rules classify
   (landing page, data analysis, automation, content, deploy,
   trading, general) and the output says Nexus was not used.
2. **Search** — score every skill in the Skillpedia public static
   index (`/api/index.json`, cached locally after first fetch)
   against the keywords.
3. **Risk gate** — label each candidate by content signals:
   - spend money / execute trades: **strong warning**, released only
     after three confirmations (`confirmations_required: 3` — allow
     money skills? amount cap? confirm this exact execution?). They
     are listed under `pending_confirmation`, never auto-recommended.
   - delete data / handle raw credentials / insider or illegal:
     **blocked**. Credentials must go through a secure channel
     (vault / secure form), never pasted in chat.
   - execute code / publish externally: **warned**.
   The direct recommendation is the top `ok`/`warn` candidate.

## Fireworks Nexus

Built for the Fireworks Ultra-fast Buildathon. Set the key in the
environment (never commit it):

```bash
export FIREWORKS_API_KEY=<your key>   # or AI_FLEET_NEXUS_API_KEY
python3 router.py "帮我做一个落地页"
# summary shows: nexus: Fireworks Nexus Auto -> served by <model> in <ms> ms
```

Optional: `AI_FLEET_NEXUS_BASE_URL` (default
`https://api.fireworks.ai/inference/v1`), `AI_FLEET_NEXUS_MODEL`
(default `auto` = Nexus Auto). No key: local-rule fallback, clearly
labelled in the output.

## Disclosure

Built during Fireworks Buildathon week (Dec 2026). Octopus (agent
collaboration platform) and Skillpedia (skill library) are pre-existing
projects by the same team and serve as the disclosed foundation;
the Skill Router in this repository is new work from Buildathon week.
