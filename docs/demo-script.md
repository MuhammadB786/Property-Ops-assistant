# Corbel: CEO demo script (about 6 minutes)

**Before you start:** open the live site (https://corbel-property-ops.vercel.app) or run the app on your laptop (see `web/README.md`). Log in once as `manager.maple@example.com` to check it works, then log out. Make the browser window full screen. Pick light or dark in the user menu (bottom of the sidebar); light reads best on a projector.

## 1. Sign in (30 seconds)
Open Corbel. Point to the headline on the right, "Every answer, backed by the page it came from," and the picture under it: an answer next to the page it was quoted from.
> "This is Corbel, our operations assistant. Everything it tells you comes from our own documents, and it always shows the page."

Log in as `manager.maple@example.com` (password from your `.env`, `DEMO_USER_PASSWORD`).

## 2. Ask a real question (2 minutes)
On **Ask**, open the property menu at the bottom left of the question box ("All properties") and pick **Maple Court Apartments**. Type:
```
Rent came in on the 7th. What late fee do we charge on $1,450?
```
- Point to **Strong match** and the quoted sentences. "It doesn't make anything up: these are the exact words from the current policy."
- Point to the **Sources** column on the right. It shows the page the answer came from, with the quoted lines marked. Click the small number **2** after another sentence and the page switches. "Every sentence has its page."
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
Open **Work orders**. Point to the line above the list, for example "3 waiting: 1 emergency, 1 urgent, 1 routine." The most urgent one is open on the right. (Run `uv run scripts/seed_work_orders.py` beforehand if the queue is empty.)
- On the **Emergency** work order: "A tenant reported a leak through the web form. Corbel classed it as an emergency using our own procedure, and shows the rule it used." Point to **Why this is an emergency** and the **Respond** time.
- Click **Approve** at the bottom right, show the confirmation, and approve it. "Nothing reaches a technician until a manager approves it. The AI never acts on its own."
- Optional: open the routine one in the list and click **Reject** to show that a reason is required and the tenant is told.

## 5. Close (30 seconds)
- Resize the window narrow (or open it on a phone) to show it works on mobile.
- Switch to dark mode in the user menu (your name, bottom left).
> "Access follows each person's role and properties: a staff login at Maple Court sees only Maple Court and company documents, and can't approve or upload."

**If something goes wrong:** a "This didn't load" box that mentions the backend means the API window isn't running. Start it again with `uv run uvicorn backend.api.app:app --port 8000` and press **Try again**.
