#!/usr/bin/env bash
# Deploys the app to a Hugging Face Docker Space (the Space builds the Dockerfile).
#   HF_SPACE=<user>/<space> scripts/deploy_hf.sh
# Sends in a single commit the files tracked by git (and new ones not ignored) needed by the build,
# with scripts/space_README.md as the Space's README.md (sdk: docker header). Never .env.
# Space secrets (once): hf spaces secrets ... or Settings > Variables and secrets.
set -euo pipefail
cd "$(dirname "$0")/.."

: "${HF_SPACE:?set HF_SPACE=<user>/<space>, e.g. HF_SPACE=myaccount/brevane scripts/deploy_hf.sh}"
HF=(uvx --from huggingface_hub hf)

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

git ls-files --cached --others --exclude-standard -- Dockerfile .dockerignore pyproject.toml uv.lock backend data frontend \
  | grep -v -E '(^|/)(\.env|node_modules/|dist/|__pycache__/)' \
  | rsync -a --files-from=- ./ "$STAGE/"
cp scripts/space_README.md "$STAGE/README.md"

"${HF[@]}" repos create "$HF_SPACE" --repo-type space --space-sdk docker --public --exist-ok
"${HF[@]}" upload "$HF_SPACE" "$STAGE" . --repo-type space --delete "*" \
  --commit-message "deploy $(git rev-parse --short HEAD)$(git diff --quiet HEAD -- backend frontend data || echo '+dirty')"

echo "Space : https://huggingface.co/spaces/$HF_SPACE"
echo "App   : https://${HF_SPACE/\//-}.hf.space"
