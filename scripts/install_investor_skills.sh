#!/usr/bin/env bash
# Clones wallstreetgpt/investor-skills for your own use into .investor-skills/ (gitignored).
# Not bundled with this repo: its terms forbid redistribution. Pinned to a reviewed commit;
# override with INVESTOR_SKILLS_REF=<commit> after reviewing the newer code yourself.
set -euo pipefail
cd "$(dirname "$0")/.."
REF="${INVESTOR_SKILLS_REF:-96135cf4b2cb08b157139de1fc8a3db37682ed4a}"
DIR=.investor-skills
if [ ! -d "$DIR/.git" ]; then
  git clone --quiet https://github.com/wallstreetgpt/investor-skills.git "$DIR"
fi
git -C "$DIR" fetch --quiet origin
git -C "$DIR" checkout --quiet "$REF"
echo "investor-skills @ $(git -C "$DIR" rev-parse --short HEAD) in $DIR"
