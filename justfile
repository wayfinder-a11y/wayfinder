# Wayfinder — Task Runner (https://github.com/casey/just)
set shell := ["bash", "-euo", "pipefail", "-c"]

default:
    @just --list

# Install Python venv, Chromium, and frontend dependencies
install:
    uv venv --clear .venv
    uv pip install --python .venv/bin/python -r backend/requirements.txt
    .venv/bin/playwright install chromium
    cd frontend && npm ci

# Enable local pre-commit secret & hygiene hook
install-hooks:
    git config core.hooksPath .githooks
    chmod +x .githooks/pre-commit
    @echo "Installed .githooks/pre-commit"

# Run local FastAPI server (defaults to 8081 because 8080 may be occupied)
dev port="8081":
    PORT={{port}} .venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port {{port}} --reload

# Build React + Vite SPA into backend/static/
build:
    cd frontend && npm run build

# Run backend pytest suite
test *args:
    .venv/bin/pytest -v backend/tests/ {{args}}

# Run Playwright + axe-core + mobile E2E accessibility audit
a11y:
    .venv/bin/python scripts/verify_e2e_a11y.py

# Full pre-commit quality gate
check: build test a11y

# Deterministically package extension/ into a Chrome Web Store / sideload ZIP
package-ext out="wayfinder-extension.zip":
    .venv/bin/python -c 'import pathlib, zipfile; out = pathlib.Path("{{out}}"); root = pathlib.Path("extension"); files = sorted(p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts); zf = zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED); [zf.write(p, p.relative_to(root).as_posix()) for p in files]; zf.close(); print(f"Packaged {len(files)} files -> {out} ({out.stat().st_size} bytes)")'

# Verify live deployment (HTTP health, routes, extension ZIP, 390x844 mobile UI)
smoke url="https://wayfinder.cloud.run":
    .venv/bin/python scripts/smoke_live.py --url {{url}}

# Deploy to Cloud Run (preserving existing env vars) and run live smoke checks
deploy project="wayfinder-2027" region="us-central1" service="wayfinder-studio" url="https://wayfinder.cloud.run":
    gcloud run deploy {{service}} --source . --region {{region}} --project {{project}} --quiet
    just smoke {{url}}

# Format Terraform/OpenTofu files (supports both tofu and terraform)
tf-fmt:
    TF=$(command -v tofu || command -v terraform); "$TF" fmt -recursive infra/terraform

# Validate Terraform/OpenTofu configuration offline (no credentials required)
tf-validate:
    TF=$(command -v tofu || command -v terraform); "$TF" fmt -check -recursive infra/terraform && "$TF" -chdir=infra/terraform init -backend=false && "$TF" -chdir=infra/terraform validate

# Preview Terraform/OpenTofu changes against remote state
tf-plan *args:
    TF=$(command -v tofu || command -v terraform); "$TF" -chdir=infra/terraform plan {{args}}
