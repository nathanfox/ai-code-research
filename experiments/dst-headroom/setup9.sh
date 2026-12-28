#!/bin/bash
# The nine other candidates: clones them at fixed commits, restores and builds the PawPrint guests.
# Run setup.sh and pawprint/setup.sh first. Only the "fetch" part uses the network.
# COYOTE_ONLY=1 fetches just the five that Coyote can test, and needs no PawPrint.
set -euo pipefail
cd "$(dirname "$0")"
export COPYFILE_DISABLE=1
tar --no-xattrs -cf - pawprint check9.sh own9.sh fair.sh ownfair.sh pauses.sh fixes | ./box off-tar
{ echo "COYOTE_ONLY=${COYOTE_ONLY:-}"; cat <<'IN'; } | ./box fetch
set -euo pipefail
get() { # folder repo old-commit fix-commit
  for k in "old $3" "fix $4"; do d=/work/$1/${k%% *}; [ -d "$d/.git" ] && continue
    mkdir -p "$d"; git init -q "$d"; git -C "$d" fetch -q --depth 1 "https://github.com/$2" "${k##* }"; git -C "$d" checkout -q FETCH_HEAD; done; }
get wolv    JasperFx/wolverine           e80185b33ec75ab16e399b5eb2919c530b613100 bbaa69e1761046a7804ce4aad41686486ec04dc9
get rabbit  JasperFx/wolverine           8d9667e856ba033a44e99d5f6259433a08d9d1c2 f0524b08fc050ad3194a56bacd2bc69d897c060c
get acolyte Vasar007/Acolyte.NET         a3cb535b8c951735486c5bcdf7f68e3d4bde66f6 03a7e8ff75572ea6a9fe6573d79099fa4bc3b158
get apexa   sebastienros/apex            c1c48868f0278947e390d054ec6040178e71bfd2 b6f0b398e29b79c5a4b8ef5ca4b2b0f0ef4c7a13
get apexb   sebastienros/apex            b6f0b398e29b79c5a4b8ef5ca4b2b0f0ef4c7a13 f7acbdf5b6a0cb98c0cce8a90c78fc8713826b64
more="hlmon hlcomp garnet"
if [ -n "$COYOTE_ONLY" ]; then more=; else
get hlcomp  xshaheen/headless-framework  56a31a531acba4968f11c8dfb512cc3626387da7 5cccd2538e1af18bfd488b747c2297ddedc5f4eb
get hlmon   xshaheen/headless-framework  90c92d7fc69212e8eca32aa22113d39da7c24915 33ca8477230592bfb4a8d186feaf3602fa9eb4c1
get garnet  microsoft/garnet             19890aac7990dd6d8f9e4dcf001dffea66ca4dbd 19b10874bbd668cdf3117eea6a510f8379ca9f8b
fi
r() { dotnet restore "$@" -p:NuGetAudit=false -v q; }
for v in old fix; do
  for h in acolyte wolv rabbit $more; do r h/$h -p:Variant=$v -p:HarnessTfm=net10.0; done
  for a in apexa apexb; do r h/apex -p:Repo=$a -p:Variant=$v -p:HarnessTfm=net10.0; done
  [ -n "$COYOTE_ONLY" ] || for g in acolyte apexa apexb hlmon hlcomp wolv garnet; do r pawprint/guests/$g -p:Variant=$v; done; done
IN
[ -z "${COYOTE_ONLY:-}" ] || { echo "ready: ./box off <<<'bash /work/check9.sh'"; exit; }
./box off <<'IN'
set -euo pipefail
for v in old fix; do for g in acolyte apexa apexb hlmon hlcomp wolv garnet; do dotnet build pawprint/guests/$g --no-restore -c Release -p:Variant=$v -v q -clp:ErrorsOnly; done; done
IN
echo "ready: ./box off <<<'bash /work/check9.sh', then ./box off <<<'JOBS=8 bash /work/pawprint/sweep9.sh'"
