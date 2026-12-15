# Shortlist

A job search plugin for applying to a few roles you have a real shot at.

Works with Codex, Claude Code, Cursor, Gemini CLI and GitHub Copilot.

Shortlist started as one person's job search setup. The outreach that got replies was a short note to a named person, so a big part of Shortlist is finding that person and drafting the note.

Give it your LinkedIn URL or your resume and it'll find roles that fit. For each one you approve, it fine-tunes your own resume for that role and saves it as a Google Doc, finds who's screening for the role and drafts a note to them. Everything lands in Notion, Google Sheets or a CSV, whichever you already use.

It won't fill out an application, submit one or send a message. That part's on you.

## What you need

- Claude Code, Codex or another agent that reads Agent Skills
- Python 3.10 or newer
- Optionally, a Notion or Google Drive connector for the tracker, and an email or note-taker connector so it can find stories you've told
- Optionally, the [Prose](https://labs.slashy.com) MCP server. When it's connected, reach-out has it write the note to the hiring manager. Each note uses some Prose credit.

## Install

The `.agents` and `.claude-plugin` folders only tell Codex and Claude Code how to install it. The skills themselves live in `skills/` and are shared by every tool.

### Codex

```bash
codex plugin marketplace add smallball300/shortlist
```

Then open the Plugins Directory, pick the Shortlist marketplace and install it.

### Claude Code

```
/plugin marketplace add smallball300/shortlist
/plugin install shortlist@shortlist
```

### Cursor, Gemini CLI, GitHub Copilot and other Agent Skills tools

Copy the folders in `skills/` into your tool's skills folder and keep `bin/` and `shortlist/` next to them. Your tool's docs will say where that folder is.

### Recommended: Firecrawl

Shortlist runs without any API key. Connecting the Firecrawl MCP server with a key from [firecrawl.dev](https://firecrawl.dev) makes search better. Built-in search tools mostly skip Ashby, the job board a lot of AI startups use, and in one test Ashby held about half the good matches. Firecrawl also powers the search for who's screening each role. Shortlist mentions this once a day at most when no key is connected.

## First run

Say "set me up with Shortlist" and paste your LinkedIn URL or drop in your resume. You'll get one screen showing what it figured out: target roles, company stage, location and so on. Fix anything in one reply. It only asks about work mode and salary if it couldn't work them out. Then you get your first roles, 5 by default (the `roles_per_run` setting).

## What it does

| Skill | What it does | What you do |
| --- | --- | --- |
| setup | Reads your profile, works out your targets, creates the tracker | Confirm one screen |
| find-roles | Finds new roles on Ashby, Greenhouse, Lever and VC portfolio boards and drops the ones you have no shot at | Approve the ones you want |
| tailor | Fine-tunes your resume for an approved role and saves it as a Google Doc in your Resumes folder, one subfolder per company | Check the estimates it lists, then apply |
| reach-out | Finds the person who screens, verifies their email, drafts a short note (4 sentences by default, `note_max_sentences`) | Send it |
| answer | Answers a long application question with one true story | Paste it into the form |

It also learns in the background. It keeps a watchlist of companies you liked and finds their competitors and lookalikes. Every 2 weeks by default (`taste_review_days`) it looks at what you liked and skipped and changes up to 3 search settings (`taste_max_changes`). You'll see each change and how to undo it.

## Your data

Everything about you lives in `~/.shortlist/`, or in `$SHORTLIST_HOME` if you set it. None of it goes in the plugin folder.

| File | What's in it |
| --- | --- |
| `facts.md` | Every claim it's allowed to use, tagged as from your resume, told by you, or an estimate |
| `resume.json` | Your base resume, copied once from the one you already have |
| `resumes/` | Each tailored copy, plus the Word file it uploads |
| `profile.json` | Your targets and filters. Only what differs from the defaults. `shortlist profile schema` lists every setting |
| `rules.md` | Corrections you've made, so they stick. Bullets under `## Banned phrases` and `## Never mention` are enforced by the checks |
| `tracker.csv` | Your roles, also used to catch duplicates |
| `watchlist.csv` | Companies it's watching |
| `taste.csv` | What you liked and skipped, and why |

Shortlist writes to only two places: your tracker and your Resumes folder in Google Drive. Everything else it only reads. It keeps the snippets you confirm and never saves raw emails or transcripts.

## Resumes

Shortlist never writes a resume from scratch. At setup it copies the resume you already have. For each role it reorders your bullets, rewrites the ones it touches in Google's XYZ format of what you did, how much and how, swaps in better ones from your facts, and can switch a title to another true title you've listed. It can't add a job or change a company, date, location or your contact details, and a check stops it if it tries.

Every resume comes out in the Harvard layout: centered name and contact, bold underlined section headings, bold company with the location on the right, and italic title with the dates on the right. Font, size and page cap come from the `resume` setting (Times New Roman, 10pt, 2 pages by default).

## Quality checks

You don't see a resume, note or answer until it passes these:

- Every number and name traces back to your facts file or the job post.
- No em dashes, no stock AI phrases, and no parentheses except around acronyms.
- Nothing from your never-mention list, and nothing that says AI wrote it.
- Notes, answers and why-us answers stay under their length settings (`note_max_sentences`, `answer_max_words`, `why_us_max_sentences`).

To run them yourself:

```bash
python3 bin/shortlist gate draft.txt --kind note --job posting.txt
```

## Develop

```bash
python3 -m unittest discover -s tests -t .
```

The fixtures in `tests/fixtures/` are made-up people. Each case is a draft plus the exact checks it should fail. When you add a correction, add a fixture for it.

## License

MIT
