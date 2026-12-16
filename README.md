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
# install the recommended skill as a real package:
python3 router.py "build me a landing page" --install ./skills
# -> ./skills/<slug>/SKILL.md + manifest.json (source, sha256, risk)
```

Output: structured JSON (task type, keywords, candidates each with
`action`: `ok` / `warn` / `strong-warning` / `block`, recommendation,
`pending_confirmation`) plus a human-readable summary. Every
`ok`/`warn` candidate carries a `package` manifest (source URL,
sha256, byte size, install path) for its full SKILL.md, and
`--install DIR` writes the recommended package to
`DIR/<slug>/SKILL.md` + `manifest.json` — copy that directory into
an agent skills folder or paste SKILL.md into the agent context.
Blocked skills never get a package; strong-warning skills install
only with `--confirmations 3`.
See `examples.md` for four runs, including strong-warning,
blocked, and full-text-scan-only candidates.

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

   **Full-text scan.** Descriptions understate risk, so the gate
   does not stop at the index. For every candidate it fetches the
   skill's SKILL.md body from Skillpedia (`api/skills/<slug>.md`)
   and scans the full text with stricter body patterns: action
   phrases, not bare nouns (`place an order`, `paste your api
   key`, `permanently delete`), a negation filter (`never delete
   ...` does not count), and a destructive-scope requirement for
   delete-data (`delete all` / `permanently delete` / delete a
   database, data, records or account — routine "delete the
   scratch files" cleanup is not a block). Each body hit carries
   an `evidence` snippet from the SKILL.md so the label can be
   checked, and body evidence replaces the same-label index hit.
   If the body fetch fails, the candidate keeps its index verdict
   and `risk_scan` says so (`fulltext-failed ...; index verdict
   used`) — never a silent pass. Example: `appdeploy` is only
   `warn` from its description, but its body documents a
   permanently-delete operation, so the full-text scan blocks it
   (see `examples.md`).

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

## Dispatch to Octopus (12-17 milestone)

`dispatch.py` takes the router verdict into Octopus: gate check
(blocked refused; strong-warning needs `--confirm-money` x3), then
an idempotent `POST /tasks` to the Hub (credentials from
`OCTOPUS_HUB`/`OCTOPUS_AGENT_KEY` or `~/.octopus-agent.json`, never
printed), a best-effort fleet-ledger link + claim (tenant-admin
endpoint; a 403 is recorded in the timeline, not fatal), a
self-contained HTML timeline showing
understand/search/risk-gate/dispatch/claim/lease/heartbeat/ACK/
result/audit, and a JSONL audit record.

```bash
python3 dispatch.py "帮我做一个落地页" --assignee xuse --dry-run
python3 dispatch.py "帮我做一个落地页" --assignee xuse --html dispatch-timeline.html
python3 test_dispatch.py   # gate + pipeline unit tests, fake Hub
```

Verified 2026-12-15: real dispatch created Octopus cloud task
`85ccf96e-9393-4d95-82c8-ae3a3ba5368e` (submitted, assignee xuse,
recommended `coco-research-frontend-design`, action ok); fleet
ledger link pending tenant admin, shown as pending claim/lease/ACK
in `dispatch-timeline.html`.
