# Usage: ./box off <<<'JOBS=4 bash /work/pawprint/sweep.sh'   (after pawprint/setup.sh)
# Splits the seeds into chunks, one single-CPU process each: one process with many threads leaves CPUs idle.
export R=/work/pawprint/runner/bin/Release/net10.0/Runner.dll DOTNET_PROCESSOR_COUNT=1
N=${N:-2000}; NP=${NP:-500}; CHUNKS=${CHUNKS:-20}
job() { # variant guest scenario first count
  local t0=$SECONDS out; [ "$3" = - ] && set -- "$1" "$2" "" "$4" "$5"
  out=$(dotnet $R /work/pout/$2-$1/bin/$2.dll $4 $5 $3 2>&1); local e=$?
  # One write per job, so that parallel jobs don't mix.
  printf '%s\n' "$(echo "== $1 $2 ${3:--} first=$4 count=$5 exit=$e seconds=$((SECONDS-t0))"; echo "$out" | grep -v 'runtime dirs')"; }
export -f job
echo "arch $(uname -m), $(nproc) CPUs, ${JOBS:-4} jobs"
echo "## replay"; for i in 1 2 3 4 5; do for s in 9 17; do echo "old PollyGuest - $s 1"; done; done | xargs -P "${JOBS:-4}" -L1 bash -c 'job "$@"' _
echo "## sweep"
for v in old fix; do for x in "PollyGuest - $NP" "FtpGuest - $N" "MemoGuest cascade $N" "MemoGuest evaluation $N"; do set -- $x
  c=$(($3/CHUNKS)); for i in $(seq 0 $((CHUNKS-1))); do echo "$v $1 $2 $((i*c)) $c"; done; done; done | xargs -P "${JOBS:-4}" -L1 bash -c 'job "$@"' _
echo "## done"
