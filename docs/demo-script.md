# CEO demo script (about 6 minutes)

**Before you start:** run the backend and the web app on your laptop (see `web/README.md`), log in once as `manager.maple@example.com` to check it works, then log out. Make the browser window full screen. Pick light or dark in the user menu (bottom of the sidebar); light reads best on a projector.

## 1. Sign in (30 seconds)
Open the web app. Point to the line on the left: "Every answer, with the page it came from."
> "This is our operations assistant. Everything it tells you comes from our own documents, and it always shows where."

Log in as `manager.maple@example.com` (password from your `.env`, `DEMO_USER_PASSWORD`).

## 2. Ask a real question (2 minutes)
On **Ask**, set "Answering for" to **Maple Court Apartments**. Type:
```
Rent came in on the 7th. What late fee do we charge on $1,450?
```
- Point to **Strong match** and the quoted sentences. "It doesn't make anything up: these are the exact words from the current policy."
- Click the small number **1** after a sentence. The **Sources** margin opens that section with the sentence highlighted. "One click to the source, with the section and page."
- Click **Open the file at page 1** to show the original PDF.
- Optional: "The 2024 version had a daily fee. It's retired, so it's never used."

Then show what happens when the documents don't cover something. Try these before the meeting and use one that shows **No strong match** (search results depend on the documents loaded):
```
Do we reimburse staff for gym memberships?
```
```
What is the office Wi-Fi password?
```
> "No strong match. It says so instead of guessing. That's the behaviour you want from a tool staff rely on."

## 3. Documents (1 minute)
Open **Documents**.
- "Every policy, procedure and lease the team can read, with the property it applies to and who's allowed to see it."
- On **Rent and late fee policy**, click **1 older** to show the version history. "Old versions are kept for the record but never used in answers."
- Click **Upload** to show the drag-and-drop window, then close it (or drop a small PDF to show the progress bar and "searchable now").

## 4. Work orders (1.5 minutes)
Open **Work orders**. Point to the line that counts what is waiting, for example "3 waiting for review: 1 emergency, 1 urgent, 1 routine." (Run `uv run scripts/seed_work_orders.py` beforehand if the queue is empty.)
- On a red **Emergency** card: "A tenant reported a leak through the web form. The system classified it as an emergency using our own procedure, and quotes the rule it used." Point to **Why it's emergency** and the respond-by time.
- Click **Approve**, show the confirmation, and approve it. "Nothing reaches a technician until a manager approves it. The AI never acts on its own."
- Optional: click **Reject** on a routine card to show that a reason is required and the tenant is told.

## 5. Close (30 seconds)
- Resize the window narrow (or open it on a phone) to show it works on mobile.
- Toggle dark mode in the user menu.
> "Access follows each person's role and properties: a staff login at Maple Court sees only Maple Court and company documents, and can't approve or upload."

**If something goes wrong:** a red "can't reach the backend" box means the API window isn't running. Start it again with `uv run uvicorn backend.api.app:app --port 8000` and press **Try again**.
