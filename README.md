# CSV Name A2A Agent

This is a tiny Agent2Agent (A2A) JSON-RPC agent for Copilot Studio. It reads the first value from the `name` column in `data.csv` and returns it.

## Run locally

```powershell
python agent.py
```

The local URLs are:

- Agent card: `http://localhost:8080/.well-known/agent-card.json`
- A2A endpoint: `http://localhost:8080/a2a`

## Test locally

```powershell
Invoke-RestMethod -Uri http://localhost:8080/a2a -Method Post -ContentType "application/json" -Body '{
  "jsonrpc": "2.0",
  "id": "1",
  "method": "message/send",
  "params": {
    "message": {
      "kind": "message",
      "messageId": "local-test-1",
      "role": "user",
      "parts": [
        { "kind": "text", "text": "Fetch the name from the CSV." }
      ]
    }
  }
}'
```

You should see `suraj` in the returned task artifact and agent message.

## Connect to Copilot Studio

Copilot Studio needs a reachable HTTPS URL. For local testing, expose this server with Dev Tunnels, ngrok, or another HTTPS tunnel.

Example with Dev Tunnels:

```powershell
devtunnel host -p 8080 --allow-anonymous
```

If your tunnel URL is `https://example.devtunnels.ms`, restart the agent with:

```powershell
$env:PUBLIC_BASE_URL="https://example.devtunnels.ms"
python agent.py
```

Then in Copilot Studio:

1. Open your agent.
2. Go to the area for adding an external agent.
3. Choose `Agent2Agent`.
4. Enter the endpoint URL, not the card URL:

```text
https://example.devtunnels.ms/a2a
```

Copilot Studio should discover the card from:

```text
https://example.devtunnels.ms/.well-known/agent-card.json
```

Ask Copilot Studio something like:

```text
Fetch the name from the CSV.
```

The external agent returns:

```text
suraj
```
