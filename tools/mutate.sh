#!/usr/bin/env bash
# Mutation check: each rule mutation must make `node --test tests/` fail. Restores rules.js after.
set -u
cd "$(dirname "$0")/.."
cp js/rules.js tools/.rules.js.bak
trap 'cp tools/.rules.js.bak js/rules.js; rm -f tools/.rules.js.bak' EXIT
mutate() {
  cp tools/.rules.js.bak js/rules.js
  python3 -c "import sys;p='js/rules.js';s=open(p).read();a,b=sys.argv[1],sys.argv[2];assert a in s,a;open(p,'w').write(s.replace(a,b,1))" "$1" "$2"
  if node --test tests/ >/dev/null 2>&1; then echo "SURVIVED: $3"; else echo "caught:   $3"; fi
}
mutate "pity >= PITY_PULL - 1" "pity >= PITY_PULL" "pity one pull late"
mutate "pity >= PITY_PULL - 1" "pity >= PITY_PULL - 2" "pity one pull early"
mutate "tenthWithoutSR ? SR_UP" "false ? SR_UP" "no ten-pull guarantee"
mutate "const target = lower ?? filled.find((f) => rank(f) > rank(r));" "const target = filled.find((f) => rank(f) > rank(r)) ?? lower;" "empty rarity passes up first"
mutate "rate: 0.04" "rate: 0.05" "SSR rate wrong"
mutate "first: prev?.first ?? now" "first: now" "first-drawn time overwritten"
