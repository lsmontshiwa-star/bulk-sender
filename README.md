# Bulk Sender

Send personal email campaigns from as many inboxes as you like, controlled from one Google Sheet.
A small Python program does the sending over normal mailbox logins (SMTP), so there is no Apps Script 100-a-day cap.
It runs free on GitHub, so nothing to install, or on any computer.

## What it does

- **Campaigns**
  - A campaign has up to 3 emails: email 1, then follow-ups after a set number of days.
  - Follow-ups go in the same thread, from the same inbox.
  - Each campaign sends only on its days and hours, in its own time zone. For example, Mon-Fri 08:00-17:00 Africa/Johannesburg, or America/New_York.
- **Many inboxes**
  - Gmail, Google Workspace, Outlook / Microsoft 365, Zoho, or your own domain's mailbox.
  - Each inbox sends one email per run, at least 8 minutes apart, up to its daily max.
  - New inboxes warm up: 5 a day, then +5 every 3 days.
- **Personal touches**
  - `{{first_name|there}}`, `{{company}}`, any column you add.
  - `{Hi|Hello}` variations.
  - An optional AI opening line per person. It can use web research (Tavily) and Gemini or any OpenAI-compatible API (OpenAI, Groq, OpenRouter, Mistral...).
- **Stops itself**
  - It reads each inbox for replies, "stop" requests and bounces, and ends that person's sequence.
  - Stops and bounces go on a Suppression list that no campaign will email.
  - Out-of-office replies are ignored.
- **Safety**
  - DRY_RUN is on at the start: emails are written and shown in the Log, not sent.
  - A campaign that still has a `[placeholder]` is held back.
  - PAUSE stops everything.
  - Every email has your name, your address, a "reply stop" line and an unsubscribe header.

## How much can it send?

**Total per day = number of inboxes × what each inbox can safely send.** Mailbox providers allow more, about 500 a day for free Gmail and 2,000 for Google Workspace. But cold email sent faster than about 30-50 a day per inbox lands in spam.

So **1,500 a day ≈ 30 to 50 warmed-up inboxes**:
- Spread over 6-10 separate domains, 3-5 inboxes each.
- Each domain needs SPF, DKIM and DMARC set.
- Don't send cold email from your main business domain.
- Expect 3-4 weeks of warm-up before full volume. The warm-up columns handle the ramp.

## Set up (about 30 minutes, once)

1. **The sheet.**
   1. Make a new Google Sheet.
   2. Open Extensions > Apps Script, delete what's there, paste in `apps_script/Code.gs` and Save.
   3. Reload the sheet. A **Bulk Sender** menu appears.
   4. Run **1. Set up this sheet** and allow the permissions it asks for.
2. **Publish the sheet's connection.**
   1. In Apps Script: Deploy > New deployment > type **Web app**.
   2. Set "Execute as: Me" and "Who has access: Anyone". Deploy.
   3. Back in the sheet: **4. Connection details** shows the URL and the secret token.
3. **The runner.**
   1. Use this GitHub repository (or your own copy).
   2. Go to Settings > Secrets and variables > Actions and add two secrets: `SHEET_API_URL` and `SHEET_API_TOKEN`.
   3. Make a GitHub token: Settings > Developer settings > Fine-grained tokens. Give it this repo only, with Actions: Read and write.
   4. In the sheet: **3. Save an API key**, type `GITHUB`, and paste the token.
   5. In the Settings tab, put `GITHUB_REPO` = `owner/repo`.
4. **Inboxes.**
   1. For each inbox, turn on 2-step verification and make an **app password**. For Gmail that's myaccount.google.com/apppasswords.
   2. Then use **2. Add or update an inbox**.
   3. Fill in "From name".
   4. Run **Test my inboxes**. After about a minute, "Last error" shows OK or what's wrong.
5. **A campaign.**
   1. Use **New campaign from a recipe**: job hunting, client outreach, partnerships, event invite or reconnect.
   2. Replace every `[bracketed]` part.
   3. Add contacts in the Contacts tab, using the same campaign name.
   4. Set Status to `RUN`.
6. **Practise, then go.**
   1. Run once with DRY_RUN = TRUE and read the previews in the Log.
   2. Set DRY_RUN = FALSE.
   3. Run **Start sending automatically**.

Optional keys, saved with **3. Save an API key**:
- `TAVILY` turns on web research.
- `GEMINI` comes from Google AI Studio.
- `AI` is any OpenAI-compatible key. Set AI_PROVIDER = openai and AI_BASE_URL in Settings.

## Run it on a computer instead of GitHub

Put `SHEET_API_URL=...` and `SHEET_API_TOKEN=...` in a file called `.env` in this folder, set RUNNER = computer in Settings, then:

```
pip install -r requirements.txt
python -m bulksender loop --every 10
```

Other commands are `python -m bulksender tick` (one run) and `python -m bulksender test` (check every inbox).

## Sheet tabs

| Tab | What goes there |
| --- | --- |
| Settings | Switches: PAUSE, DRY_RUN, how often it runs, AI settings, your address |
| Inboxes | One row per sending inbox, with its limits and health. Passwords are not stored here; they are in the script's private storage |
| Campaigns | Status (RUN / PAUSE), hours, time zone, daily limit, subject, emails, AI prompt, results |
| Contacts | Campaign, Email, First name, Company, Website, plus any columns you want to use as `{{tags}}`. Status columns fill themselves |
| Suppression | Addresses or whole domains that are never emailed |
| Log | Every email sent, previewed, skipped, replied, bounced, stopped |
| Recipes | Starter campaigns you can copy and adapt |

## Public or private repository

- **Public:** free unlimited runs, so you can set TICK_MINUTES to 5. Anyone can read the code and the run logs. The logs mask every email address (th***@bi***.com), and passwords, keys and contacts are never in the repository.
- **Private:** nobody else sees it. You get 2,000 free minutes a month, which is enough for one run every 10 minutes during working hours.

## Rules you are responsible for

- **Unsolicited email law differs by country.**
  - In South Africa, POPIA limits direct marketing by email to people who haven't agreed to it. Business addresses are a different case from personal ones, so check before you start.
  - In the US, CAN-SPAM needs your real name, a postal address and a working opt-out. This tool adds all three.
- **Use real, checked addresses.** Bounces above about 2% damage your inboxes quickly.
- **Respect "stop" at once.** The tool does this, but also reply by hand if someone asks.

## Add your own helpers

`bulksender/enrich.py` has two lists:
- `RESEARCH` finds facts about a contact.
- `WRITERS` turns facts into a line.

Add a function, register it, and pick it in Settings.
