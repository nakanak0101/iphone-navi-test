#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="iphone-navi"
PROJECT_NUMBER="750641898048"
REPO="nakanak0101/iphone-navi-test"
BRANCH="docs/firebase-hosting-iphone-only-setup-20261210"
POOL_ID="github-iphone-navi"
PROVIDER_ID="iphone-navi-repo"
SERVICE_ACCOUNT_ID="github-firebase-preview"
LOCATION="global"

command -v gcloud >/dev/null || { echo "gcloud CLI is required."; exit 1; }
gcloud config set project "$PROJECT_ID" >/dev/null
STATE="$(gcloud projects describe "$PROJECT_ID" --format='value(lifecycleState)')"
[[ "$STATE" == "ACTIVE" ]] || { echo "Project is not ACTIVE: $STATE"; exit 1; }

if ! gcloud iam workload-identity-pools describe "$POOL_ID" --project="$PROJECT_ID" --location="$LOCATION" >/dev/null 2>&1; then
  gcloud iam workload-identity-pools create "$POOL_ID" --project="$PROJECT_ID" --location="$LOCATION" --display-name="GitHub Actions for iPhone NAVI"
fi

if ! gcloud iam workload-identity-pools providers describe "$PROVIDER_ID" --project="$PROJECT_ID" --location="$LOCATION" --workload-identity-pool="$POOL_ID" >/dev/null 2>&1; then
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER_ID" \
    --project="$PROJECT_ID" --location="$LOCATION" --workload-identity-pool="$POOL_ID" \
    --display-name="iphone-navi-test restricted GitHub workflow" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref,attribute.event_name=assertion.event_name" \
    --attribute-condition="assertion.repository == '$REPO' && assertion.ref == 'refs/heads/$BRANCH' && assertion.event_name == 'workflow_dispatch'"
fi

if ! gcloud iam service-accounts describe "$SERVICE_ACCOUNT_ID@$PROJECT_ID.iam.gserviceaccount.com" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud iam service-accounts create "$SERVICE_ACCOUNT_ID" --project="$PROJECT_ID" --display-name="GitHub Firebase preview deploy"
fi

SA="$SERVICE_ACCOUNT_ID@$PROJECT_ID.iam.gserviceaccount.com"
POOL_NAME="projects/$PROJECT_NUMBER/locations/$LOCATION/workloadIdentityPools/$POOL_ID"
PROVIDER_NAME="$POOL_NAME/providers/$PROVIDER_ID"
MEMBER="principalSet://iam.googleapis.com/$POOL_NAME/attribute.repository/$REPO"

gcloud iam service-accounts add-iam-policy-binding "$SA" \
  --project="$PROJECT_ID" --role="roles/iam.workloadIdentityUser" --member="$MEMBER" >/dev/null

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
echo "No service-account key was created. No Firebase deployment was performed."
