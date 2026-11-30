# Release verification · 30 November 2026

See [Phase 4.1 verification](phase-41-acceptance.md) for the current conversational agent checks. The results below cover the earlier Phase 2 release.

Release source: Phase 2 implementation commit `f0f0a43` after Phase 1 `e4d4ef2`. Subsequent release-note changes contain documentation only.

## Results

| Check | Result |
| --- | --- |
| Phase 1 backend gate before Phase 2 | 4 passed |
| Full local SQLite suite | 20 passed, 2 PostgreSQL-only tests skipped |
| Full isolated PostgreSQL suite | 22 passed |
| Production Next.js and TypeScript build | Passed |
| Dependency audit after PostCSS patch | 0 npm vulnerabilities |
| Clean Git clone, no `.env` / LLM key | Docker startup passed, all three services healthy |
| Same-origin HTTP smoke on port 3000 | Passed |
| Full Phase 2 HTTP rehearsal | Passed |
| Named-volume persistence across complete stack recreation | Passed |
| Append-only PostgreSQL event trigger | Rejected update as expected |
| Browser worker/form/contractor flow | Passed |
| Real Wispr Flow insertion, device TTS | Manual check still required |
| Real optional LLM provider | Not configured; only mocked boundary tests run |

Two warnings come from upstream AnyIO/Starlette and LangGraph checkpoint deprecations. They do not fail the tests. No intended-worker usability, production pilot or impact measurement is claimed.

## Clean-clone rehearsal

A local Git clone under ignored `tmp/clean-clone` was used with Compose project `swarhaq_phase2_clean`, isolated network and its own fresh PostgreSQL volume. The existing workspace web container was temporarily stopped to free port 3000; its database records were preserved.

```sh
docker compose -p swarhaq_phase2_clean -f tmp/clean-clone/docker-compose.yml up -d --build
docker compose -p swarhaq_phase2_clean -f tmp/clean-clone/docker-compose.yml run --rm --no-deps -e TEST_DATABASE_URL=postgresql+psycopg://swarhaq_demo:local_demo_only@db:5432/swarhaq api python -m pytest -q
python tmp/clean-clone/scripts/smoke.py
python tmp/clean-clone/scripts/e2e_phase2.py
docker compose -p swarhaq_phase2_clean -f tmp/clean-clone/docker-compose.yml down
docker compose -p swarhaq_phase2_clean -f tmp/clean-clone/docker-compose.yml up -d --no-build --wait
python tmp/clean-clone/scripts/e2e_phase2.py --verify
python tmp/clean-clone/scripts/smoke.py
```

The rehearsal creates fictional A104 (25 × ₹80) and B205 (10 × ₹100), rejects stale approvals, replays an exact commit without duplication, denies private B205 to the contractor, explicitly shares it, declines it, and independently acknowledges A104. Both new batches remain at zero confirmed wages/receipts. The `--verify` mode checks their persisted final state after restarting. Run the creation mode only on a fresh isolated demo database; it intentionally refuses existing aliases.

The isolated test containers were stopped afterward. Its test volume and ignored local clone are retained for inspection. The primary application is restored on localhost:3000 with its own original fictional records.

## Browser observations

At desktop width: worker dictation-equivalent typed input prepared A104, a separate `nahi` paused it without saving, correction produced fresh version/readback, and a separate `haan` created the shared batch. The manual form created B205 privately at ₹100. Contractor sign-in showed A104 and S001 only, reviewed the complete A104 snapshot and acknowledged it, clearing the pending count. A narrow mobile batch detail had no horizontal overflow; navigation, sign-out and composer remained available. Typed insertion was tested, not represented as actual external dictation.

No real key, worker record, photo, payment transfer or external message was used.
