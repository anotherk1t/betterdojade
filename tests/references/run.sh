set -euo pipefail

cp tests/references/preferences.js .test-sources/prototype/preferences/panel.test.js
cp tests/references/test_delay_service.py .test-sources/services/delay/
npm run test:coverage -- .test-sources/prototype/preferences \
  --coverage.include=.test-sources/prototype/preferences/preferences.js \
  --coverage.include=.test-sources/prototype/preferences/ui-preferences.js
cd .test-sources/services/delay
python -m coverage run --source=. -m unittest discover -v
python -m coverage report --include=delay_service.py,predictor.py --precision=2
