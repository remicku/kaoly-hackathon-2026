#!/usr/bin/env bash
# Déploie sur Railway : le service construit le Dockerfile du dépôt (fichiers ignorés par git exclus, donc jamais .env).
# Une fois par machine : npx @railway/cli login, puis npx @railway/cli link (projet « brevane », service « brevane »).
# Variables (une fois) : npx @railway/cli variables --service brevane --set ANTHROPIC_API_KEY=... --set DEMO_EMAIL=...
set -euo pipefail
cd "$(dirname "$0")/.."
npx -y @railway/cli up --service "${RAILWAY_SERVICE:-brevane}" --ci -m "deploy $(git rev-parse --short HEAD)"
echo "App : https://brevane-production.up.railway.app"
