# Testing

## Automated

```bash
npm run test:run      # 77 Vitest tests
npm run build         # production build

cd services/delay
python3 -m unittest test_predictor -v   # 4 predictor tests

cd services/status
python3 -m unittest test_status -v      # 46 status tests
```

CI uses Node 22. On Node 26, the built-in localStorage needs a file and the
Vitest workers must not share it:

```bash
NODE_OPTIONS="--localstorage-file=$TMPDIR/bikerouter-test" \
  npx vitest run --no-file-parallelism
```

CI:
- `.github/workflows/test.yml` — Vitest, production build, and delay predictor tests.
- `.github/workflows/status.yml` — status service tests.

## Manual demo checklist

- Fixed A→B returns transit, MEVO, and own-bike routes.
- MEVO availability shows counts or clear unknown state.
- Delay dashboard loads; model vs ZTM visible.
- `/healthz` and `/predictions` respond.
- `/status` reports each dependency.
- No console errors.
- No visible “Live”/“real-time” claims.
- Demo completes in under 5 minutes.
