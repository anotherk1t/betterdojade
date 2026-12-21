#!/usr/bin/env bash
set -euo pipefail

cp tests/references/preferences.js .test-sources/prototype/preferences/panel.test.js
cp tests/references/test_delay_service.py .test-sources/services/delay/
npm run test:coverage -- --config tests/references/vitest.config.js
cd .test-sources/services/delay
python -m coverage run --source=. -m unittest discover -v
python -m coverage report --include=delay_service.py,predictor.py --precision=2
