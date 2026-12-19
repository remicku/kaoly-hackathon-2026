#!/usr/bin/env bash
# Deploys to Railway: the service builds the repository's Dockerfile (files ignored by git excluded, so never .env).
# Once per machine: npx @railway/cli login, then npx @railway/cli link (project "brevane", service "brevane").
# Variables (once): npx @railway/cli variables --service brevane --set ANTHROPIC_API_KEY=... --set DEMO_EMAIL=...
set -euo pipefail
cd "$(dirname "$0")/.."
npx -y @railway/cli up --service "${RAILWAY_SERVICE:-brevane}" --ci -m "deploy $(git rev-parse --short HEAD)"
echo "App : https://brevane-production.up.railway.app"
