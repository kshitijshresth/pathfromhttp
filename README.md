# pathfromhttp

Can this code be reached from an external HTTP endpoint?

pathfromhttp answers that question with static analysis. It finds the functions a web framework invokes when an HTTP request arrives (entry points), builds a call graph of your project, and searches for a path from any entry point to a target function. When it finds one, it prints the exact call chain as evidence.

## Install

Requires Python 3.9 or newer.

```
git clone <this repository>
cd pathfromhttp
python -m pip install -e .
```

## Usage

```
pathfromhttp check <repo> --target <function>
pathfromhttp entrypoints <repo>
pathfromhttp callgraph <repo>
pathfromhttp triage <repo> <sarif-file>
pathfromhttp premises <repo>
pathfromhttp guard <repo> <watchlist.json> [--base <snapshot>]
pathfromhttp bench benchmarks/golden.json
pathfromhttp recall <repo>
pathfromhttp cleanup <repo>
pathfromhttp group <repo> <targets.json>
pathfromhttp owner <repo> --target <function>
pathfromhttp recheck <repo> <accepted.json>
```

`recall` measures entry-point coverage against registration sites in the source. `cleanup` lists declared packages that are never imported, and duplicate packages doing the same job. `group` groups targets by shared entry point, so one fix closes many findings. `owner` reports CODEOWNERS and top git authors for a target and its entry point. `recheck` re-tests accepted risks against current code and alerts when an acceptance no longer holds. `check --prompt` prints a fix prompt for a coding agent.

`check` also reports the entry auth level of the path: `admin`, `authenticated`, or `no auth signal` (no decorator, permission class or dependency was found; global middleware is not seen, so this is not proof a route is public).

`triage` gives a reachability verdict per finding in a SARIF file. `premises` groups the unresolved calls that block NOT_REACHABLE verdicts into ranked closed questions; answering them in order removes blocker groups. `guard` alerts when a watched function (for example one implicated in a past finding) is reachable, newly reachable since a base snapshot, or reachable with weaker auth than required, and exits non-zero for CI.

`--target` takes a qualified name such as `app.models.User.verify_password`. A unique suffix such as `verify_password` also works. Add `--json` to `check` for machine-readable output.

### Git-history-aware analysis

```
pathfromhttp reach analyze <repo> --save <name>
pathfromhttp reach diff <repo> <snapshot_a> <snapshot_b>
```

`reach analyze` saves a snapshot of the call graph and entry points to `.reach/<name>/graph.json`. `reach diff` compares two snapshots and reports changes: UNCHANGED, CONTENT_CHANGED, RENAMED_OR_MOVED, ADDED, REMOVED, REACHABILITY_CHANGED, or AMBIGUOUS_MATCH (when multiple functions share the same content hash). It uses structural identity (content hashes) to detect renames and moves across Git history.

Example:

```
$ pathfromhttp reach diff myrepo v1.0 v1.1
[REMOVED] app.get_order
[UNCHANGED] app.get_user
[REACHABILITY_CHANGED] app.helper (reachability: REACHABLE -> NOT_REACHABLE)
[CONTENT_CHANGED] app.index
[RENAMED_OR_MOVED (now: api.fetch)] app.data_fetch
```

Example:

```
$ pathfromhttp check tests/fixtures/multi_module --target util.vuln
Verdict: REACHABLE
Target: util.vuln (util.py:1)
Path:
  app.index (app.py:9)
  -> helpers.process (helpers.py:4)
  -> util.vuln (util.py:1)
```

## Verdicts

| Verdict | Meaning |
|---|---|
| REACHABLE | A path exists using only calls that were resolved precisely. The path is printed. |
| LIKELY_REACHABLE | A path exists, but at least one hop was matched by method name only because the receiver type is unknown. Hops marked `~>` are those. This can be a false positive. |
| NOT_REACHABLE | The search finished without crossing any call it could not resolve. |
| UNKNOWN | The search crossed a call it could not resolve (for example a call through a variable), or no entry points were detected, so absence cannot be proven. |

UNKNOWN is a deliberate answer: the tool never turns "I could not see" into "no".

Exit codes for `check`: 0 NOT_REACHABLE, 1 REACHABLE or LIKELY_REACHABLE, 2 UNKNOWN, 3 error.

## What it recognizes

Entry points (Python, Flask and FastAPI families):

- Flask: `@app.route`, `@bp.route`, and `get`/`post`/`put`/`delete`/`patch` shortcuts on Flask or Blueprint objects
- Flask: `add_url_rule`, including `view_func=Cls.as_view(...)`
- Flask: class-based handlers decorated with `X.route(...)` and `X.add_resource(Cls, ...)` (verb methods are the entry points)
- Flask: request hooks such as `before_request`, `after_request`, `teardown_appcontext`, `errorhandler`, in decorator form and call form
- FastAPI: `@app.get`, `@app.post`, and other HTTP method decorators on FastAPI or APIRouter objects
- FastAPI: `@app.websocket`, `@app.api_route`, and similar decorators
- FastAPI: `@app.middleware` and `@app.exception_handler` for middleware and exception handlers
- FastAPI: `Depends` and `Security` dependency injection (functions and classes passed as dependencies become entry points)
- FastAPI: route registration calls like `app.add_api_route`, `router.add_api_websocket_route`, and constructor calls like `APIRoute`, `WebSocketRoute`

Call graph: imports (absolute, relative, aliased, re-exported), methods and `self` calls, inheritance and overrides, `super()`, constructors, local and module-level instances, decorators and the functions they wrap, functions passed as callbacks. Test directories and test files are skipped.

## Evaluation

`pathfromhttp bench benchmarks/golden.json` clones six real codebases and scores hand-verified targets. It exits non-zero if any verdict is confidently wrong.

| repo | functions | entry points | reachable | unknown | time |
|---|---|---|---|---|---|
| microblog (Flask) | 118 | 37 | 58 | 47 | 0.3s |
| flasky (Flask) | 137 | 54 | 72 | 51 | 0.3s |
| Mealie (FastAPI) | 1,976 | 348 | 718 | 624 | 6.3s |
| Paperless-ngx (Django/DRF) | 1,606 | 141 | 492 | 589 | 5.9s |
| Wagtail (Django) | 5,573 | 172 | 851 | 2,484 | 12.2s |
| Saleor (Django/GraphQL) | 7,250 | 1,326 | 4,012 | 2,509 | 39.1s |

14 hand-verified targets: 14 correct, 0 abstentions, 0 confidently wrong. Unknown is reported honestly where dynamic calls block a proof; it is not counted as correct. This is still a small target set, and entry-point recall is not measured against ground truth.

## Limitations

- Python only. Flask, FastAPI, Django/DRF and GraphQL resolver entry points are supported; other frameworks are not.
- Static analysis only: routes registered at runtime, configuration, feature flags and reverse-proxy rules are not seen.
- Calls through variables, reflection (`getattr`) and registries cannot be resolved and produce UNKNOWN when they are on the searched paths.
- Dispatch that goes through data rather than calls (task queues referenced by name, signals, ORM event listeners) is not modeled.
- Name-matched hops (LIKELY_REACHABLE) can be false positives.
- A call on an untyped value whose method name is also a method name of a builtin type (`get`, `update`, `pop`, ...) is reported as ambiguous and does not block NOT_REACHABLE, so NOT_REACHABLE results list those calls as reduced confidence.
- Class-based handlers are only detected when the registration is in the same file as the class.
- Module-level code that runs at import time is ignored.
- Dependency injection (FastAPI `Depends` and `Security`) is recognized only when the dependency is a project function or class; calls through external dependencies are ignored.

## Development

```
python -m pip install pytest
python -m pytest
```

Fixtures in `tests/fixtures` each carry an `expected.json` with the correct verdict and path.