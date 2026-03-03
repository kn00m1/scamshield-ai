#!/bin/bash
# ScamShield AI - Local Firebase Deployment Script
# For local dev use only. CI/CD deploys via GitHub Actions.
#
# Required env vars (set in your shell or .env.local):
#   GEMINI_API_KEY
#   SCAMSHIELD_API_KEY

set -e

echo "ScamShield AI - Local Deployment"
echo "================================"

# Validate required env vars
if [ -z "$GEMINI_API_KEY" ]; then
    echo "Error: GEMINI_API_KEY not set. Export it or add to .env.local"
    exit 1
fi
if [ -z "$SCAMSHIELD_API_KEY" ]; then
    echo "Error: SCAMSHIELD_API_KEY not set. Export it or add to .env.local"
    exit 1
fi

# Check if firebase CLI is installed
if ! command -v firebase &> /dev/null; then
    echo "Firebase CLI not found. Installing..."
    npm install -g firebase-tools
fi

# Check if logged in
echo "Checking Firebase authentication..."
firebase projects:list > /dev/null 2>&1 || {
    echo "Please login to Firebase..."
    firebase login
}

# Use the correct project
echo "Setting project to your-gcp-project-id..."
firebase use your-gcp-project-id

# Set secrets from env vars
echo "Setting environment secrets..."
echo "$GEMINI_API_KEY" | firebase functions:secrets:set GEMINI_API_KEY
echo "$SCAMSHIELD_API_KEY" | firebase functions:secrets:set SCAMSHIELD_API_KEY

# Deploy
echo "Deploying Cloud Functions..."
firebase deploy --only functions

echo ""
echo "Deployment complete!"
echo "Endpoint: https://asia-south1-YOUR_PROJECT_ID.cloudfunctions.net/guvi_honeypot"
