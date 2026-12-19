#!/usr/bin/env bash
# Déploie l'app sur un Space Docker Hugging Face (le Space construit le Dockerfile).
#   HF_SPACE=<user>/<space> scripts/deploy_hf.sh
# Envoie en un seul commit les fichiers suivis par git (et les nouveaux non ignorés) utiles au build,
# avec scripts/space_README.md comme README.md du Space (en-tête sdk: docker). Jamais .env.
# Secrets du Space (une fois) : hf spaces secrets ... ou Settings > Variables and secrets.
set -euo pipefail
cd "$(dirname "$0")/.."

: "${HF_SPACE:?définir HF_SPACE=<user>/<space>, ex. HF_SPACE=moncompte/brevane scripts/deploy_hf.sh}"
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
