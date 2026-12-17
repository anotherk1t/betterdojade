# Tests for unmerged modules

The routing branch does not contain the preferences panel or the delay backend.
The preparation script exports only the two required directories from pinned Git
objects into an ignored directory. No application import points at these files.

Use a fresh checkout, Node 22 and a Python 3.12 virtual environment.
Run these commands from the repository root in Bash. In a shallow checkout,
fetch the pinned objects first with `git fetch --depth=1 origin 0c7cead8532bd533e69c4afc1435a3a6372da297 7e4a46fa241c06ed589e256fec4679aae8376aba`.

```bash
npm ci
bash tests/references/prepare.sh
python -m pip install -r .test-sources/services/delay/requirements.txt coverage
bash tests/references/run.sh
```

The repository's regular Vitest job does not prepare pinned dependencies.
Run the reference checks separately. Preparation runs once per clean checkout. It refuses to overwrite an existing
`.test-sources` directory. Use LF for the LightGBM artifact because the loader
uses byte offsets. The tests use local fixtures, a loopback HTTP server on an
ephemeral port and mocked stop lookups. The original predictor tests load the
real booster. The service tests control its output to assert exact API values.

For a baseline, omit the two test copies in the run script. The ordinary app suite runs separately on a clean checkout.
V8 covers routing and data modules by default. The dashboard runs in jsdom and
its inline script is outside that coverage denominator.

When the modules land, run the panel tests against the integrated imports and
move the service tests next to the predictor tests. Retire the corresponding
snapshot step so subsequent changes to the integrated modules are exercised.
