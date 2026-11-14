# Testing

## Automated

```bash
npm run test:run      # 77 Vitest tests
npm run build         # production build

cd services/delay
python3 -m unittest test_predictor -v   # 4 predictor tests
```

CI: `.github/workflows/test.yml`
- Vitest + build on Ubuntu.
- Python predictor tests with NumPy/LightGBM.

## Manual demo checklist

- Fixed A→B returns transit, MEVO, and own-bike routes.
- MEVO availability shows counts or clear unknown state.
- Delay dashboard loads; model vs ZTM visible.
- `/healthz` and `/predictions` respond.
- No console errors.
- No visible “Live”/“real-time” claims.
- Demo completes in under 5 minutes.
