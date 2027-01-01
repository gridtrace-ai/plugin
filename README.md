# Gridtrace Team Plugin

Official Gridtrace plugin for Team subscribers. Combines four layers:

1. **Data tools (`mcp.json`)**: 32 read-only tools at `https://api.gridtrace.ai/mcp`.
2. **Domain rules (`skills/gridtrace-analyst/SKILL.md`)**: rules for the German electricity market, EEG settlement, storage, grid constraints, corporate groups and quota use.
3. **Charts in the chat**: with `skills/gridtrace-charts/` the assistant draws charts in the Gridtrace design directly in the chat, unasked and in any form, from bars to a radar chart or heatmap. Programs that cannot draw, such as a terminal, answer with a table.
4. **Python scripts (`scripts/`)**:
   - `combine_timeseries.py`: joins up to 366 days of quarter-hourly solar, wind or park generation with day-ahead prices and support-suspension periods.
   - `gridtrace_client.py`: client with retry handling and cursor pagination for `POST /v1/units/search`.
   - `run_recipe.py` and `recipes/*.py`: the 10 API recipes as executable scripts.

## Prerequisites

A Gridtrace Team subscription. In Claude, Claude Code, ChatGPT and Codex the connection is made by signing in with the Gridtrace account; no API key is required.

## Signing in

On first use the program opens the Gridtrace sign-in page. Sign in, select the team and allow access. The program then retrieves data on behalf of the team and within its quota.

- Each connected program starts with a limit of 1,000 objects per month. The team can change the limit, disconnect a program or allow it again in the Gridtrace app under Settings, API & Agents.
- Access ends when the person leaves the team or the Team subscription ends.

## Installation

### Claude Code

```
/plugin marketplace add gridtrace-ai/plugin
/plugin install gridtrace@gridtrace
```

Then open `/mcp`, select Gridtrace and choose Authenticate. To receive new versions automatically, enable auto-update for the marketplace under `/plugin`, Marketplaces.

### Claude (web and desktop app)

Open Customize, Plugins, Add marketplace, and enter `gridtrace-ai/plugin`. Then install Gridtrace and connect it with the Gridtrace account.

To use the data tools without the plugin, add a custom connector with the address `https://api.gridtrace.ai/mcp` and sign in.

### ChatGPT

Add a custom connector with the address `https://api.gridtrace.ai/mcp`, select OAuth and sign in.

### OpenAI Codex

```bash
codex plugin marketplace add gridtrace-ai/plugin
codex plugin add gridtrace@gridtrace
codex mcp login gridtrace
```

### Gemini CLI and Cursor

These programs connect with an API key of the team, created in the Gridtrace app under Settings, API & Agents.

```bash
gemini extensions install https://github.com/gridtrace-ai/plugin
```

Gemini CLI asks for the API key during installation. For Cursor, set `GRIDTRACE_API_KEY` in the environment and place this folder in `~/.cursor/plugins/local/gridtrace`.

### Python scripts

The scripts call the REST API, which accepts API keys only, and read the key from the environment variable `GRIDTRACE_API_KEY`. `combine_timeseries.py` and `gridtrace_client.py` use only the Python standard library; the scripts in `scripts/recipes/` require `requests` (`pip install requests`).

## Deterministic Time-Series Examples

Compare ground-mounted solar capture prices in Brandenburg vs. Bayern across all 12 months of 2025 (3 free API requests, 0 objects):

```bash
python3 scripts/combine_timeseries.py \
  --source solar-fleet \
  --regions Brandenburg,Bayern \
  --segment ground_mounted \
  --year 2025
```

List all 10 bundled workflow recipes:

```bash
python3 scripts/run_recipe.py --list
```

## Protecting an API key

- Do not enter an API key in a chat with an assistant.
- Assistants that run commands on your computer can read environment variables. Use a separate API key for each program; each key can be given its own monthly limit and revoked individually in the Gridtrace app.
