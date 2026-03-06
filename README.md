# GroqXNotion
Notion is cool! But paying for AI sucks ;-;

Use models available via Groq for free with Notion's database. I use it with my papers, auto populating the Summary (based on what you are working on!), Author names and also some interesting questions which might be fun to look at! But you could use it with whatever you like the principles remain the same. You might need to edit the code a bit

Also you get to chat with your papers, comes in clutch when you want to find that one paper :)

## Setup

```bash
pip install notion-client groq requests
```

## 1. Get your Groq API Key

Groq provides fast, free inference for open-source models like LLaMA 3.

1. Go to [https://console.groq.com](https://console.groq.com) and sign up or log in.
2. In the left sidebar, click **API Keys**.
3. Click **Create API Key**, give it a name (e.g. `paper-pipeline`), and copy the key.
4. Paste it into `config.py`:
   ```python
   GROQ_API_KEY = "gsk_..."
   ```

> **Free tier limits:** The free tier allows ~12,000 tokens/min on `llama-3.3-70b-versatile`.
> If you hit rate limits frequently, upgrade to Dev Tier at
> [https://console.groq.com/settings/billing](https://console.groq.com/settings/billing)
> or reduce `DEFAULT_TOP_K` in `chat.py`.

---

## 2. Get your Notion API Key

1. Go to [https://www.notion.so/my-integrations](https://www.notion.so/my-integrations).
2. Click **+ New integration**.
3. Give it a name (e.g. `Paper Pipeline`), select your workspace, and click **Submit**.
4. On the next screen, copy the **Internal Integration Secret** (starts with `ntn_` or `secret_`).
5. Paste it into `config.py`:
   ```python
   NOTION_TOKEN = "ntn_..."
   ```

---

## 3. Set up your Notion Database

### 3a. Create the database

1. Open Notion and create a new **full-page database** (Table view recommended).
2. Name it anything you like, e.g. `Research Papers`.

### 3b. Add the required properties

The pipeline reads and writes these exact property names — spelling and type must match:

| Property Name    | Type           | Purpose                                      |
|------------------|----------------|----------------------------------------------|
| `Name`           | Title          | Paper title (default, already exists)        |
| `Link`           | URL            | arXiv or OpenReview URL                      |
| `Author`         | Text           | Auto-filled by pipeline                      |
| `Publication Date` | Text         | Auto-filled venue + year (e.g. `NeurIPS (2024)`) |
| `Key findings`   | Text           | AI-generated summary (pipeline trigger field) |
| `Categories`     | Multi-select   | Research tags — add your own options         |
| `Published at`   | Select         | Venue abbreviation (e.g. `ICLR`, `arXiv`)   |

> **Tip:** The pipeline detects unprocessed papers by checking if `Key findings` is empty.
> Any paper with a blank `Key findings` field will be processed on the next run.

### 3c. Suggested Categories (Multi-select options)

Add these as options to the `Categories` property — the AI will pick from this list:

```
Reinforcement Learning, Imitation Learning, Robot Learning, Manipulation,
Navigation, Perception, Vision-Language Models, Transformers, Diffusion Models,
World Models, Sim-to-Real, Multi-Task Learning, Foundation Models,
Long-Horizon Planning, Representation Learning, SLAM
```

Feel free to add or remove any to match your research focus.

You can find a template [here](https://www.notion.so/GrokXNotion-Template-31b8afb63d7b807c8b9de20dfe74a9d0). 

### 3d. Connect the integration to your database

Notion integrations only have access to pages you explicitly share with them:

1. Open your database page in Notion.
2. Click the **...** menu (top-right) → **Connections**.
3. Find your integration (e.g. `Paper Pipeline`) and click **Connect**.

### 3e. Get the Database ID

1. Open your database in a browser.
2. The URL looks like:
   ```
   https://www.notion.so/yourworkspace/694545husdjhfiuhih349869?v=...
   ```
3. Copy the 32-character hex string between the last `/` and the `?` — that's your Database ID.
4. Paste it into `config.py`:
   ```python
   DATABASE_ID = "694545husdjhfiuhih349869"
   ```

---

## Customising the research lens

Edit `PERSONAL_RESEARCH_CONTEXT` in `config.py` to change the thematic focus
injected into both the summary prompts and the chat system prompt.

---

## Running the Autocomplete Pipeline
```bash
python main.py
```

Set `DRY_RUN = True` in `config.py` to preview changes without writing to Notion.

---

## Chatting with your papers

```bash
python chat.py
```

This loads every paper from your Notion database into a context window and lets
you ask anything — comparisons, theme discovery, open questions, etc.

---

### Chat commands

| Command    | Effect                                         |
|------------|------------------------------------------------|
| `/list`    | Print all paper titles with index numbers      |
| `/refresh` | Re-fetch papers from Notion (resets history)   |
| `/clear`   | Clear conversation history (keeps papers)      |
| `/exit`    | Quit                                           |
