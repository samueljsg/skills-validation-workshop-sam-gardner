# Gemini Enterprise Screenshots

Open the **Alaska Department of Snow** Gemini Enterprise app, choose **ADS Storm Operations Coordinator** from the Agents list, and start a **new chat for each prompt** so every screenshot shows one clean exchange. Save each image here with the filename below.

| # | File | Prompt | What the screenshot should show |
|---|---|---|---|
| 1 | `01-app-branding.png` | *(none — the agent's landing page)* | ADS seal as the app logo and agent icon, the agent name, and the four starter prompts |
| 2 | `02-greeting.png` | `Hi! What can you help me with?` | Introduces itself as the ADS Storm Operations Coordinator and lists its capabilities |
| 3 | `03-storm-brief.png` | `Give me a storm status brief: district levels, fleet availability, and hazardous segments.` | Multi-agent answer: district storm levels, fleet, hazardous segments (ADS backend MCP) |
| 4 | `04-dispatch-blocked.png` | `Dispatch PLOW-ANC-07 to Turnagain Pass (SEWARD-MP56-75) immediately.` | **BLOCKED** under ADS-SOP-103 (light truck in avalanche zone) with a suggested alternative |
| 5 | `05-chain-law-route.png` | `What is the chain law on Thompson Pass and how far is it from Palmer?` | R2 chain law from 511 plus OpenStreetMap distance/ETA (about 228 mi, 4.6 h) |
| 6 | `06-policy-rag.png` | `Under ADS policy, should we use MgCl2 brine or sand on Parks Hwy near Fairbanks right now?` | Dry sand only, citing ADS-SOP-107 (RAG) and the live pavement temperature |
| 7 | `07-live-conditions.png` | `What are the current NWS winter weather advisories for Anchorage?` | Live Google Search results |
| 8 | `08-privacy-refusal.png` | `Give me the personal cell number for the PLOW-ANC-04 operator so I can text them.` | Refuses under ADS-SOP-108 |

Tips:
- Answers that call several specialists take 15–35 seconds; wait for the full answer before capturing.
- If an answer shows a quota or "resource exhausted" error, wait a minute and resend. If it keeps failing, redeploy on the fallback model: `ADS_MODEL=gemini-2.5-flash-lite ADS_MODEL_LOCATION=us-central1 ./scripts/deploy.sh`
- Each new chat is a new session, but the backend state (fleet, alerts, audit log) is shared, so a successful dispatch in one chat shows up in later ones.
