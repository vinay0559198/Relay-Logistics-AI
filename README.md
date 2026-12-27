# Relay Logistics AI

Relay is a shipment tracking website where customers can ask a question in chat or on a browser call, follow a shipment on a map, and check the latest delivery estimate with an eight-digit tracking code.

**You can add your own shipment data, customize the included n8n automation and run Relay locally.** The integrated setup uses n8n to route each request, a local Qwen model through Ollama to interpret questions, and Bolna for browser calls. The standalone demo works with Python alone.

![Relay shipment dashboard with a delivery delay, route map and Bolna call button](website.jpg)

*The website with Bolna voice enabled. The standalone demo includes the tracking chat and map.*

## How to use Relay

1. Open the project folder in a terminal. Use Python 3.9 or newer with the system time zone database.
2. Start the local website.

   ```bash
   python3 site_server.py
   ```

3. Open [Relay in your browser](http://127.0.0.1:8790/). If that port is busy, run `python3 site_server.py --port 8890` and open [port 8890](http://127.0.0.1:8890/).
4. Type **Show me the map for 71582463**. The route starts in Chicago. Its latest scan is in Pittsburgh, and its destination is New York.
5. Close the map and ask **Why is it delayed?** Then try **What changed since the last scan?** Relay remembers the current code until you switch shipments or start a new chat.

Press **Ctrl+C** in the terminal to stop the server. The demo uses seven fictional shipments. Web chat needs no API key. [Add your data](#add-your-own-shipment-data), [connect n8n](#connect-and-customize-the-n8n-automation) or [enable browser calls](#enable-bolna-browser-calls) when you are ready.

## Try a shipment

| Tracking code | Route | Ask Relay |
| --- | --- | --- |
| 71582463 | Chicago → New York by road | How many days did the estimate change? |
| 56329174 | Miami → Boston by air | What flight is carrying it? |
| 83265041 | Long Beach → Honolulu by sea | When does it reach the port? When is final delivery? |
| 62943817 | San Diego → Los Angeles by road | Is it out for delivery? |
| 39476152 | Phoenix → Las Vegas by road | Where did the courier leave it? |
| 48217635 | Austin → Denver by road | How many cartons are there? |
| 88644785 | Seattle → Portland by road | What is the next planned stop? |

- **Map** shows the origin, latest scanned city and destination. Solid lines connect recorded stops. Dashes show planned travel. Select a pin or a city for details.
- **Journey** shows scan times in each city's local time. **Shipment details** includes the carrier, transport mode, contents, weight and handling instructions.
- **Check a date** compares a requested date with the latest estimate. **Save** adds the code to **My shipments** in this browser.

The sample dates are fixed in December 2026. An estimate can expire. The map uses approximate city centers and recorded scans. It has no live GPS feed. Relay only answers status questions and cannot place, cancel or reschedule orders.

## Add your own shipment data

Keep the public examples in [shipments.json](shipments.json). For a local test, copy them to a separate file.

```bash
cp shipments.json shipments.local.json
```

1. In `shipments.local.json`, duplicate one object in the outer array. Give the copy a unique eight-digit string such as `"90001234"`. Keep the quotes so a leading zero survives.
2. Edit its `origin`, `destination` and `freight` fields. Choose an existing example with the same transport mode. Keep the carrier, vehicle, goods, next stop, dates and movement description consistent.
3. Add scans from oldest to newest. The last scan sets current status and ETA. The first recorded ETA supplies the original estimate. Here is an example scan for the Chicago to New York route.

   ```json
   {
     "status": "In transit",
     "city": "Harrisburg, PA",
     "at": "2026-12-28T09:15:00-05:00",
     "eta": "2026-12-29",
     "note": "The truck resumed its route after the snow cleared."
   }
   ```

4. For this example, set `freight.next` to `"New York, NY"` and update `freight.movement` to reflect the new scan. For completed shipments, use `"Delivered"` and set the next stop to `null`.
5. Validate the file, restart the server with that file and enter **90001234** in chat.

   ```bash
   python3 demo_data.py shipments.local.json
   python3 site_server.py --data shipments.local.json
   ```

The server builds a temporary SQLite snapshot at startup. Restart after editing JSON. Custom codes stay out of the sample picker unless you add `"sample": true` to the top level of a shipment. For a new city, add its approximate latitude and longitude in [route-map.js](route-map.js) and its state time zone in [conversation.py](conversation.py). Unmapped routes have a text summary.

Use synthetic data for the demo. A tracking code alone does not authenticate a customer. Keep local data and credentials out of commits.

## Connect and customize the n8n automation

The browser and voice agent use the same Python tracking logic. Run the included workflow to let **n8n** coordinate request validation, read-only lookup and reply routing.

```mermaid
flowchart LR
    A[Web chat] --> C[Relay]
    B[Bolna browser call] --> C
    C --> D[Local Qwen or rules]
    D --> E[n8n webhook]
    E --> F[Verify inquiry]
    F --> G[Read shipment from SQLite]
    G --> H{Voice call?}
    H -->|Yes| I[Voice reply]
    H -->|No| J[Chat reply]
```

1. Open local n8n on [port 5678](http://localhost:5678/). Import [relay-workflow.json](relay-workflow.json) into a new workflow.
2. The HTTP Request nodes call Relay on port **8791**. For Docker Desktop use the included `host.docker.internal` addresses. If n8n runs directly on the same machine, change the host in all four HTTP Request nodes to `127.0.0.1`. Keep callbacks local.
3. Publish or activate the workflow. Relay uses the production webhook path `/webhook/relay-shipment-status-demo`.
4. Stop the standalone server, then run `python3 site_server.py --n8n`. For your own data, append `--data shipments.local.json`.
5. Submit a tracking question. A successful run passes through **Verify inquiry**, **Read shipment status** and the **Voice call?** branch. An unavailable workflow returns a temporary error in this mode.

To customize the automation, duplicate the workflow before editing it. For example, add an **Edit Fields** node after **Read shipment status** to label the channel using the `voice` boolean. Keep all input fields, including `job` and `voice`. Preserve the order of the callbacks and the execution ID. Return the last node's JSON response within eight seconds. Export your updated workflow to `relay-workflow.json` if you change the webhook path, then restart Relay.

Each request has a short-lived, single-use job identifier. The example workflow exchanges that identifier and the channel flag with the local server. Shipment data and conversation text stay in the application during the n8n step. The standalone mode executes the same steps locally without an n8n server.

## Enable local AI

With Ollama running on `127.0.0.1:11434` and `qwen3.5:4b` already available, run the following command.

```bash
python3 site_server.py --ollama --n8n
```

Omit `--n8n` to use Qwen with the standalone demo. The model classifies the question. Relay builds the answer from the shipment record. If Ollama is offline, built-in rules still handle common questions.

## Enable Bolna browser calls

Voice is optional. It requires your own Bolna agent, public widget key, private API key, available credits and the `cloudflared` command. Browser calls can use credits and may be recorded. The demo does not rent a phone number or send SMS.

1. In your own Bolna account, create a customer support agent that asks for an eight-digit tracking code. Set its greeting to ask the caller to speak one digit at a time.
2. Provide `BOLNA_API_KEY`, `BOLNA_AGENT_ID` and `BOLNA_WIDGET_KEY` through your local environment or secret manager. Use the public widget key only for the widget. Start the site with `python3 site_server.py --ollama --n8n --voice`.
3. In a second terminal run `python3 voice_bridge.py`. This explicitly starts a temporary Cloudflare tunnel to the authenticated voice endpoint. Open [local voice setup](http://127.0.0.1:8792/).
4. Configure an OpenAI-compatible model in Bolna with the temporary URL ending in `/v1` and the temporary token from the setup page. Use `qwen` as the model family. Select that model in the agent and save it. Keep the token private.
5. Send **48217635** in the Bolna agent's text test. After a successful reply, refresh the tracking site, select **Call Relay** and allow microphone access.

Stop the bridge with **Ctrl+C** when finished. Each new tunnel needs a fresh endpoint and token. Only the call endpoint belongs on the tunnel. Keep the dashboard, n8n, Ollama and setup page private. Bolna processes call audio and transcripts. Cloudflare carries the voice dialogue to the local bridge.

## Tests and map credits

```bash
python3 -B -m unittest
node test_map.js
```

The map test needs Node.js and Python 3. The website itself has no npm build step. The Python tests use the standard library. No tests place a real call.

The browser requests [USGS topographic map tiles](https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/) by map region. It uses simplified outlines if images are unavailable. Map services and data available from U.S. Geological Survey, National Geospatial Program.
