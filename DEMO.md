# 90-second demo

Setup: clone Mealie and Paperless-ngx next to this repo, `pip install -e .`

1. The question (10s)
   `pathfromhttp check ../paperless-ngx/src --target documents.views.CorrespondentViewSet.list`
   REACHABLE, entry auth: authenticated, exact path as evidence.

2. The CVE question (20s)
   `pathfromhttp deps ../paperless-ngx/src pickle.loads`
   Both call sites reachable, behind authenticated entry. Not "package present" - callable, by whom.

3. Honest ignorance (20s)
   `pathfromhttp premises ../mealie`
   624 unknown, and instead of a shrug: ranked closed questions that block the proof.

4. One answer, many closures (15s)
   `pathfromhttp premises ../mealie --answers answers.json`
   Two answers remove 7 blocker sites. Answer all and UNKNOWN becomes proven NOT_REACHABLE.

5. Stop the cycle (15s)
   `pathfromhttp guard ../paperless-ngx/src watch.json`
   Watched functions from past findings alert in CI if they become reachable or lose auth.

6. Proof it is measured (10s)
   `pathfromhttp bench benchmarks/golden.json`
   Six real codebases, 14 hand-verified targets, 0 confidently wrong. Deterministic, stdlib only, $0 per run.
