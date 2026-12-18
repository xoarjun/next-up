# Optional local search

For the list alone, open [Open.html](../Open.html) or import [links.csv](../links.csv). These work without setup. [Sample.html](Sample.html) shows fictional examples for the optional tracker.

## Start the wizard

Open a terminal in the **optional** folder. This starts the local wizard in your browser.

```
python3 board.py setup
```

On Windows use `py -3 board.py setup`. You need [Python](https://www.python.org/downloads/) 3.9 or newer. No additional packages or AI account are required. The terminal prints a local address if your browser does not open. Leave it running while you use the wizard. Stop with Ctrl+C when you're finished.

**Using Claude Code or Codex?** Open this folder as your project and paste this one instruction.

> Start the Next up wizard with python3 board.py setup or the Windows equivalent. Leave it running while I make my choices. Do not fill things in, sign in or enable anything for me.

**No Python yet?** Open **Set-up.html** directly. This mode prepares a private file and cannot see an existing setup. Keep the tab open until you finish. Move the downloaded `next-up-setup.json` into the **optional** folder. When Python is ready, run these commands there.

```
python3 board.py apply-setup next-up-setup.json
python3 board.py setup
```

The first command replaces this copy’s search preferences and account checklist. It leaves tracked opportunities in place. Use a new folder if you already have a setup you want to keep. The second command opens your choices for review.

## What the wizard does

1. **Your work.** Enter target titles and skills or paste a redacted CV excerpt. A local English keyword list suggests terms. Remove irrelevant guesses and add anything missing. The pasted excerpt stays on the page and clears when you request suggestions. Add public portfolio links and keywords to suggest the right work sample for each opportunity. This page does not read PDFs or visit portfolio URLs.
2. **Preferences.** Pick hiring regions, hours, async work and pay rules. The global policy option keeps unpriced jobs in your picks only when the board has supporting evidence. A global benchmark gives no guarantee of eligibility or the final amount. Check each posting.
3. **Accounts.** Choose the sites you want, do this later or skip everything. Sign in or register yourself on the provider’s site. Never paste credentials, one-time codes, cookies or keys into Next up or a chat. Check you can see real listings before confirming. If membership, payment or approval is required, mark it blocked or defer it. You do not need to buy anything to finish setup.
4. **Routine.** Select manual or daily public checks. The device clock controls daily collection. A time preference on its own installs nothing.
5. **Review.** Save your choices. When ready, choose **Check public sources now**. After that, you can preview and approve a timer. Check its first real run. [SCHEDULE.md](SCHEDULE.md) covers schedule changes and removal. Saving manual preferences does not remove an existing timer.

The local wizard saves a draft as you continue. Run the same setup command again to resume. After finishing, reopen it to edit your choices. The file-only preview may retain a draft only in the same tab.

## Use it every day

- **Public sources** · The collector covers 110 endpoints. Some return a recent slice. See **Source status** for failed and partial checks. A quiet board can mean a missed check. The rest of the directory needs individual review.
- **Accounts** · Check **Source status → My accounts**. Confirming access only records your own report. The timer never signs in or fetches private feeds. With the local server running, use **Add a listing** on a confirmed source to save a public link and listing facts for review. For other options see [GIGS.md](GIGS.md). No applications, messages or paid actions are performed.
- **Local tracking** · Run `python3 board.py serve` for decisions that save directly to this folder. Bookmark **private/index.html** to view offline. File-mode choices live in browser storage. Use **Tracker → Export changes** and `python3 board.py decisions "path/to/choices.json"` to save them to the folder.
- **More research** · [DAILY.md](DAILY.md) has an optional agent routine for checking the manual list and assessing uncertain opportunities. [GUIDE.md](GUIDE.md) describes optional assistance with interpreting a CV and work samples.

Keep the **private/** folder and any downloaded setup or decision files to yourself. These contain preferences, work links, account choices and search records. Share the original untouched ZIP only.
