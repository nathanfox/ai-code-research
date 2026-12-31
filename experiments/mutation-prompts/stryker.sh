#!/bin/bash
# stryker.sh prep <library>  (box net) a copy of the workspace with Stryker installed;  stryker.sh run <library>  (box off) the mutation run
set -euo pipefail; W=/mp/work/$2; cd "$W"; V=10.3.0
if [ "$1" = prep ]; then rm -rf mut; cp -a ws mut; cd mut; rm -rf .stryker-tmp reports
  case $2 in cron-parser) p=@stryker-mutator/jest-runner@$V;; immer) p=@stryker-mutator/vitest-runner@$V;; *) p=;; esac
  npm i --no-save --package-lock=false --legacy-peer-deps --ignore-scripts --no-audit --no-fund --silent @stryker-mutator/core@$V $p
  for x in typescript jest vitest esbuild ts-jest; do for d in ws mut; do f=$W/$d/node_modules/$x/package.json; [ ! -f $f ] || echo "$d $x $(node -p "require('$f').version")"; done; done; exit; fi
cd mut; common='"packageManager":"npm","reporters":["json"],"cleanTempDir":false,"allowEmpty":false,"concurrency":'${JOBS:-15}',"timeoutMS":10000,"logLevel":"info"'
case $2 in
 cron-parser) cat > stryker.config.json <<J
{$common,"testRunner":"jest","coverageAnalysis":"perTest","mutate":["src/**/*.ts","!src/index.ts","!src/**/types.ts"],"jest":{"projectType":"custom","config":{"testMatch":["**/tests/**/*.test.ts"],"testEnvironment":"node","transform":{"^.+\\\\.ts$":["ts-jest",{"diagnostics":false}]}}}}
J
 ;; immer) cat > stryker.config.json <<J
{$common,"testRunner":"vitest","coverageAnalysis":"perTest","mutate":["src/**/*.ts","!src/types/**"]}
J
 ;; marked) cat > stryker.config.json <<J
{$common,"testRunner":"command","buildCommand":"node esbuild.config.js","commandRunner":{"command":"node /mp/marked-tests.mjs"},"mutate":["src/**/*.ts","!src/Tokens.ts","!src/MarkedOptions.ts"]}
J
 ;; esac
time npx stryker run stryker.config.json 2>&1 | grep -vE '^\s*$' | tail -${TAIL:-40}
