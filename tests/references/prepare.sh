#!/usr/bin/env bash
set -euo pipefail

preferences=0c7cead8532bd533e69c4afc1435a3a6372da297
delay=7e4a46fa241c06ed589e256fec4679aae8376aba

mkdir .test-sources
git -c core.autocrlf=false archive "$preferences" prototype/preferences | tar -xf - -C .test-sources
git -c core.autocrlf=false archive "$delay" services/delay | tar -xf - -C .test-sources
