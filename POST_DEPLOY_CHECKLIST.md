# Post-Deploy Checklist — Audit Priority 0 Fixes

After merging `fix/audit-priority-0` and deploying to production, complete these steps.

## IAM: Grant Cloud Tasks invoker role

Cloud Tasks needs permission to call `send_delayed_callback`. Without this, scheduled callbacks will get 403s.

```bash
gcloud run services add-iam-policy-binding send-delayed-callback \
  --region=asia-south1 \
  --project=your-gcp-project-id \
  --member="serviceAccount:your-gcp-project-id@appspot.gserviceaccount.com" \
  --role="roles/run.invoker"
```

## Verify OIDC verification is active

1. Check Cloud Run logs for `send_delayed_callback`:
   ```bash
   gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="send-delayed-callback"' \
     --project=your-gcp-project-id --limit=20 --format="table(timestamp,textPayload)"
   ```
2. Look for `"Skipping OIDC verification"` — this should **not** appear in production (only local dev)
3. After a real conversation triggers a callback, confirm logs show successful OIDC verification (no 403 warnings)

## Verify SCAMSHIELD_API_KEY is accessible to callback function

1. Trigger a test conversation that reaches callback (send 15+ messages or extract a UPI ID)
2. Check logs for `"SCAMSHIELD_API_KEY not set in production"` — this should **not** appear
3. Confirm GUVI callback succeeds (log line: `"GUVI callback success"`)

## Test dashboard payload shape

1. Go to https://your-dashboard-domain.example.com/
2. Open browser DevTools → Network tab
3. Send a test scam message in Live Chat mode
4. Inspect the POST request payload — verify it matches:
   ```json
   {
     "sessionId": "...",
     "message": {"sender": "scammer", "text": "...", "timestamp": 123},
     "conversationHistory": [{"sender": "...", "text": "...", "timestamp": 123}],
     "metadata": {"channel": "WhatsApp", "language": "English", "locale": "IN"}
   }
   ```
5. Confirm response is 200 (not a Pydantic validation error)

## Verify playground HTML

1. Open `scamshield-playground.html` in a browser
2. Check the tech bar shows "Gemini 3 Flash"
3. Run a pipeline simulation — confirm it still works end-to-end

## Smoke test: full conversation flow

1. Send a KYC scam message to the honeypot endpoint
2. Confirm AI response comes back
3. Wait 10+ seconds for inactivity callback to fire
4. Check Firestore `honeypot_sessions` — verify `callback_sent: true`
5. Check Cloud Run logs — verify OIDC token was verified and GUVI callback succeeded
