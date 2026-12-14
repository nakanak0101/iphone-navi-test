#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="iphone-navi"
PROJECT_NUMBER="750641898048"
REPO="nakanak0101/iphone-navi-test"
BRANCH="docs/firebase-hosting-iphone-only-setup-20261210"
WORKFLOW_PATH=".github/workflows/deploy-chiba.yml"
WORKFLOW_REF="$REPO/$WORKFLOW_PATH@refs/heads/$BRANCH"
POOL_ID="github-iphone-navi"
PROVIDER_ID="iphone-navi-repo"
SERVICE_ACCOUNT_ID="github-firebase-preview"
LOCATION="global"
ISSUER_URI="https://token.actions.githubusercontent.com"
ATTRIBUTE_MAPPING="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref,attribute.event_name=assertion.event_name,attribute.workflow_ref=assertion.workflow_ref"
ATTRIBUTE_CONDITION="assertion.repository == '$REPO' && assertion.ref == 'refs/heads/$BRANCH' && assertion.event_name == 'workflow_dispatch' && assertion.workflow_ref == '$WORKFLOW_REF'"

command -v gcloud >/dev/null || { echo "gcloud CLI is required."; exit 1; }
ACTIVE_ACCOUNT="$(gcloud auth list --filter=status:ACTIVE --format='value(account)')"
[[ -n "$ACTIVE_ACCOUNT" ]] || { echo "No active gcloud account. Sign in to Google Cloud first."; exit 1; }
echo "Active Google account: $ACTIVE_ACCOUNT"

gcloud config set project "$PROJECT_ID" >/dev/null
STATE="$(gcloud projects describe "$PROJECT_ID" --format='value(lifecycleState)')"
ACTUAL_PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
[[ "$STATE" == "ACTIVE" ]] || { echo "Project is not ACTIVE: $STATE"; exit 1; }
[[ "$ACTUAL_PROJECT_NUMBER" == "$PROJECT_NUMBER" ]] || {
  echo "Project number mismatch. Expected $PROJECT_NUMBER, got $ACTUAL_PROJECT_NUMBER."
  exit 1
}

# Enable only the APIs needed for GitHub OIDC federation and Firebase Hosting preview.
gcloud services enable iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com firebasehosting.googleapis.com --project="$PROJECT_ID"

if ! gcloud iam workload-identity-pools describe "$POOL_ID" --project="$PROJECT_ID" --location="$LOCATION" >/dev/null 2>&1; then
  gcloud iam workload-identity-pools create "$POOL_ID" --project="$PROJECT_ID" --location="$LOCATION" --display-name="GitHub Actions for iPhone NAVI"
fi

if gcloud iam workload-identity-pools providers describe "$PROVIDER_ID" --project="$PROJECT_ID" --location="$LOCATION" --workload-identity-pool="$POOL_ID" >/dev/null 2>&1; then
  # Update existing providers too, so reruns repair stale or overly broad trust conditions.
  gcloud iam workload-identity-pools providers update-oidc "$PROVIDER_ID" \
    --project="$PROJECT_ID" --location="$LOCATION" --workload-identity-pool="$POOL_ID" \
    --display-name="iPhone NAVI GitHub OIDC" \
    --issuer-uri="$ISSUER_URI" \
    --attribute-mapping="$ATTRIBUTE_MAPPING" \
    --attribute-condition="$ATTRIBUTE_CONDITION"
else
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER_ID" \
    --project="$PROJECT_ID" --location="$LOCATION" --workload-identity-pool="$POOL_ID" \
    --display-name="iPhone NAVI GitHub OIDC" \
    --issuer-uri="$ISSUER_URI" \
    --attribute-mapping="$ATTRIBUTE_MAPPING" \
    --attribute-condition="$ATTRIBUTE_CONDITION"
fi

if ! gcloud iam service-accounts describe "$SERVICE_ACCOUNT_ID@$PROJECT_ID.iam.gserviceaccount.com" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud iam service-accounts create "$SERVICE_ACCOUNT_ID" --project="$PROJECT_ID" --display-name="GitHub Firebase preview deploy"
fi

SA="$SERVICE_ACCOUNT_ID@$PROJECT_ID.iam.gserviceaccount.com"

# Newly created service accounts can take 60 seconds or more to become visible.
# Poll with bounded backoff before granting project-level roles.
echo "Waiting for service account visibility: $SA"
visible=false
for delay in 5 10 15 20 20 20; do
  if gcloud iam service-accounts describe "$SA" --project="$PROJECT_ID" >/dev/null 2>&1; then
    visible=true
    break
  fi
  echo "Service account not visible yet; retrying in ${delay}s..."
  sleep "$delay"
done
[[ "$visible" == true ]] || {
  echo "Service account is still not visible. Wait a minute and rerun this script."
  exit 1
}

POOL_NAME="projects/$PROJECT_NUMBER/locations/$LOCATION/workloadIdentityPools/$POOL_ID"
PROVIDER_NAME="$POOL_NAME/providers/$PROVIDER_ID"
MEMBER="principalSet://iam.googleapis.com/$POOL_NAME/attribute.repository/$REPO"

gcloud iam service-accounts add-iam-policy-binding "$SA" \
  --project="$PROJECT_ID" --role="roles/iam.workloadIdentityUser" --member="$MEMBER" >/dev/null

# Firebase Hosting currently does not support custom roles; use its product-level predefined role.
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$SA" --role="roles/firebasehosting.admin" --condition=None >/dev/null

gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$SA" --role="roles/serviceusage.serviceUsageConsumer" --condition=None >/dev/null

echo
echo "WIF setup complete. Allow up to 5 minutes for IAM propagation."
echo
echo "Create these GitHub repository variables:"
echo "GCP_WIF_PROVIDER=$PROVIDER_NAME"
echo "GCP_WIF_SERVICE_ACCOUNT=$SA"
echo
echo "Trust is restricted to: $WORKFLOW_REF"
echo "WIF auth-only verification: set verify_firebase_wif=true in the existing workflow_dispatch."
echo "This mode authenticates only; leave deploy_firebase_preview=false."
echo "No service-account key was created. No Firebase deployment was performed."
