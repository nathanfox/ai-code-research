#!/bin/bash
# In the container, with network: fetch the libraries at a fixed commit and install their packages without running install scripts.
set -euo pipefail
mkdir -p /mp/work; cd /mp/work
get() { [ -d "$1/repo" ] || { mkdir -p "$1"; git clone -q "https://github.com/$2" "$1/repo"; }; git -C "$1/repo" checkout -q "$3"
  rm -rf "$1/base"; mkdir "$1/base"; git -C "$1/repo" archive HEAD | tar -x -C "$1/base"; }
get cron-parser harrisiirak/cron-parser 18299343ccf192513e6df7b135b32acf36433225
get immer immerjs/immer 06364d1444eb72619418154391762dc589c65890
get marked markedjs/marked 3ce271c1048aa788e3c7225f9e523c9932e7db89
(cd cron-parser/base && npm ci --ignore-scripts --no-audit --no-fund --silent)
(cd marked/base && npm ci --ignore-scripts --no-audit --no-fund --silent)
(cd immer/base && npx -y yarn@1.22.22 install --frozen-lockfile --ignore-scripts --silent --cache-folder /tmp/yc)
mkdir -p stryker; cd stryker; [ -f package.json ] || npm init -y > /dev/null
npm i --ignore-scripts --no-audit --no-fund --silent @stryker-mutator/core@10.3.0 @stryker-mutator/jest-runner@10.3.0 @stryker-mutator/vitest-runner@10.3.0
echo "setup done"
