# Intent: live status from a team's own tools

**Traces to:** #3178 (milestone 0.8 Live status, AC-CP-02), [`plan.md`](plan.md), [`research.md`](research.md), and the 0.7 page in [`../heads-up-display/spec.md`](../heads-up-display/spec.md).

**Who:** a delivery team that keeps its own Git host, tracker, CI server, monitoring and on-call, and opens the service's Backstage page from 0.7.

**Job:** see on that page whether the last build passed, what is open, what is deployed and whether anything is alerting, without opening five tools.

**Why now:** the owner set 0.8 as a goal on 2026-12-31 and chose to start with research and this spec (Slack, question 1).

**Outcome:** the criteria in [`spec.md`](spec.md) pass, each with a linked test, run or screenshot.

## Non-goals

- Writing to any non-Fawkes tool: no rebuilds, acknowledgements or comments from Backstage.
- Tool suite 2, and DORA from other tools (#3179).
- Storing a token anywhere but OpenBao.
