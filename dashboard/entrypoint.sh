#!/bin/sh
# Generate .streamlit/secrets.toml from environment variables at container startup.
# This avoids baking secrets into the Docker image.

mkdir -p /app/.streamlit

cat > /app/.streamlit/secrets.toml <<EOF
DASHBOARD_PIN = "${DASHBOARD_PIN}"

[api]
SCAMSHIELD_API_KEY = "${SCAMSHIELD_API_KEY}"
EOF

exec streamlit run app.py --server.port=8080 --server.address=0.0.0.0 \
  --server.fileWatcherType=none --client.showErrorDetails=false \
  --browser.gatherUsageStats=false
