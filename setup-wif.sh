#!/usr/bin/env bash
# setup-wif.sh — One-time setup for Workload Identity Federation (GitHub Actions → GCP)
#
# Replaces FIREBASE_TOKEN with keyless, secretless OIDC-based auth.
# Run this locally with an authenticated gcloud CLI (Owner/Editor on the project).
#
# Usage:
#   chmod +x setup-wif.sh
#   ./setup-wif.sh

set -euo pipefail

PROJECT_ID="your-gcp-project-id"
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format="value(projectNumber)")
SA_NAME="firebase-github-deploy"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
POOL_NAME="github-actions-pool"
PROVIDER_NAME="github-actions-provider"
GITHUB_REPO="your-github-org/scamshield-ai"
GITHUB_OWNER="your-github-org"

echo "==> Project: $PROJECT_ID (number: $PROJECT_NUMBER)"

# ---------- 1. Enable required APIs ----------
echo "==> Enabling required APIs..."
gcloud services enable \
  iamcredentials.googleapis.com \
  sts.googleapis.com \
  cloudresourcemanager.googleapis.com \
  --project="$PROJECT_ID"

# ---------- 2. Create service account ----------
echo "==> Creating service account: $SA_EMAIL"
if gcloud iam service-accounts describe "$SA_EMAIL" --project="$PROJECT_ID" &>/dev/null; then
  echo "    Service account already exists, skipping."
else
  gcloud iam service-accounts create "$SA_NAME" \
    --display-name="Firebase GitHub Actions Deploy" \
    --project="$PROJECT_ID"
fi

# ---------- 3. Grant IAM roles ----------
echo "==> Granting IAM roles..."
ROLES=(
  "roles/cloudfunctions.developer"
  "roles/run.developer"
  "roles/iam.serviceAccountUser"
  "roles/firebaserules.admin"
  "roles/firebasehosting.admin"
  "roles/secretmanager.viewer"
  "roles/storage.objectAdmin"
  "roles/firebase.admin"
  "roles/artifactregistry.writer"
  "roles/datastore.indexAdmin"
  "roles/serviceusage.serviceUsageConsumer"
)

for ROLE in "${ROLES[@]}"; do
  echo "    Binding $ROLE"
  gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="$ROLE" \
    --condition=None \
    --quiet
done

# ---------- 4. Create Workload Identity Pool ----------
echo "==> Creating Workload Identity Pool: $POOL_NAME"
if gcloud iam workload-identity-pools describe "$POOL_NAME" \
    --location="global" --project="$PROJECT_ID" &>/dev/null; then
  echo "    Pool already exists, skipping."
else
  gcloud iam workload-identity-pools create "$POOL_NAME" \
    --location="global" \
    --display-name="GitHub Actions Pool" \
    --project="$PROJECT_ID"
fi

# ---------- 5. Create OIDC Provider ----------
echo "==> Creating OIDC Provider: $PROVIDER_NAME"
if gcloud iam workload-identity-pools providers describe "$PROVIDER_NAME" \
    --workload-identity-pool="$POOL_NAME" \
    --location="global" --project="$PROJECT_ID" &>/dev/null; then
  echo "    Provider already exists, skipping."
else
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER_NAME" \
    --workload-identity-pool="$POOL_NAME" \
    --location="global" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository_owner=assertion.repository_owner,attribute.repository=assertion.repository" \
    --attribute-condition="assertion.repository_owner == '${GITHUB_OWNER}'" \
    --project="$PROJECT_ID"
fi

# ---------- 6. Bind WIF to service account ----------
echo "==> Binding WIF → service account (restricted to ${GITHUB_REPO})"
gcloud iam service-accounts add-iam-policy-binding "$SA_EMAIL" \
  --project="$PROJECT_ID" \
  --role="roles/iam.workloadIdentityUser" \
  --member="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL_NAME}/attribute.repository/${GITHUB_REPO}"

# ---------- 7. Output the provider resource name ----------
WIF_PROVIDER="projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL_NAME}/providers/${PROVIDER_NAME}"

echo ""
echo "=========================================="
echo "  Setup complete!"
echo "=========================================="
echo ""
echo "Add these as GitHub repository variables or use directly in deploy.yml:"
echo ""
echo "  WIF_PROVIDER:     $WIF_PROVIDER"
echo "  SERVICE_ACCOUNT:  $SA_EMAIL"
echo ""
echo "Verify with:"
echo "  gcloud iam workload-identity-pools providers describe $PROVIDER_NAME \\"
echo "    --workload-identity-pool=$POOL_NAME --location=global --project=$PROJECT_ID"
echo ""
echo "Next steps:"
echo "  1. Update .github/workflows/deploy.yml (already done if following the migration plan)"
echo "  2. Push to main and verify the deploy succeeds"
echo "  3. Delete the FIREBASE_TOKEN GitHub secret: gh secret delete FIREBASE_TOKEN -R $GITHUB_REPO"
echo "  4. Revoke the old Firebase CI token: firebase logout"
