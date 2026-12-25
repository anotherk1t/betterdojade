# Manual reference tests

The routing branch does not contain the preferences panel or the delay backend.
The preparation script exports two directories into `.test-sources` using pinned commits.

| Suite | Source branch | Commit |
| --- | --- | --- |
| Preferences panel | `iga/frontend-redesign` | `0c7cead` |
| Delay backend | `yan/delay-backend` | `7e4a46f` |

Use a fresh checkout, Node 22 and a Python 3.12 virtual environment.
Run these commands from the repository root in Bash. In a shallow checkout,
fetch the pinned objects first with `git fetch --depth=1 origin 0c7cead8532bd533e69c4afc1435a3a6372da297 7e4a46fa241c06ed589e256fec4679aae8376aba`.

```bash
npm ci
bash tests/references/prepare.sh
python -m pip install -r .test-sources/services/delay/requirements.txt coverage
bash tests/references/run.sh
```

Both reference suites are manual-only. The ordinary Vitest run excludes
`.test-sources`, including after preparation. The manual command loads a
separate Vitest configuration for the pinned preferences tests and runs the
pinned delay backend tests with Python. `prepare.sh` refuses to overwrite an
existing `.test-sources` directory. It preserves LF line endings for the LightGBM
artifact because the loader uses byte offsets. The tests use local fixtures, a
loopback HTTP server on an ephemeral port and mocked stop lookups. The original
predictor tests load the real booster. The service tests control its output to
assert exact API values.

To measure the reference baseline, run the manual suites on a freshly prepared
`.test-sources` directory before copying the additional tests. The default app
coverage includes routing and data modules. The dashboard tests exercise the
inline script in jsdom.

When the modules land, run the panel tests against the integrated imports and
move the service tests next to the predictor tests. Retire the corresponding
snapshot step so subsequent changes to the integrated modules are exercised.
