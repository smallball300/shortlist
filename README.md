# Shortlist

A job search plugin for applying to a few roles you have a real shot at.

Works with Codex, Claude Code, Cursor, Gemini CLI and GitHub Copilot.

Shortlist started as one person's job search setup. The outreach that got replies was a short note to a named person, so a big part of Shortlist is finding that person and drafting the note.

Give it your LinkedIn URL or your resume and it'll find roles that fit. For each one you approve, it fine-tunes your own resume for that role and saves it as a Google Doc, finds who's screening for the role and drafts a note to them. Everything lands in Notion, Google Sheets or a CSV, whichever you already use.

It won't fill out an application, submit one or send a message. That part's on you.

## What you need

- Claude Code, Codex or another agent that reads Agent Skills
- Python 3.10 or newer
- A Firecrawl API key. The free tier is enough to start: [firecrawl.dev](https://firecrawl.dev)
- Optionally, a Notion or Google Drive connector for the tracker, and an email or note-taker connector so it can find stories you've told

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

### Every tool

Connect the Firecrawl MCP server with your key.

## First run

Say "set me up with Shortlist" and paste your LinkedIn URL or drop in your resume. You'll get one screen showing what it figured out: target roles, company stage, location and so on. Fix anything in one reply. It only asks about work mode and salary if it couldn't work them out. Then you get your first 3 to 5 roles.

## What it does

| Skill | What it does | What you do |
| --- | --- | --- |
| setup | Reads your profile, works out your targets, creates the tracker | Confirm one screen |
| find-roles | Finds new roles on Ashby, Greenhouse, Lever and VC portfolio boards and drops the ones you have no shot at | Approve the ones you want |
| tailor | Fine-tunes your resume for an approved role and saves it as a Google Doc in your Resumes folder, one subfolder per company | Check the estimates it lists, then apply |
| reach-out | Finds the person who screens, verifies their email, drafts a note of 4 sentences or fewer | Send it |
| answer | Answers a long application question with one true story | Paste it into the form |

It also learns in the background. It keeps a watchlist of companies you liked and finds their competitors and lookalikes. Every 2 weeks it looks at what you liked and skipped and changes at most 3 search settings. You'll see each change and how to undo it.

## Your data

Everything about you lives in `~/.shortlist/`, or in `$SHORTLIST_HOME` if you set it. None of it goes in the plugin folder.

| File | What's in it |
| --- | --- |
| `facts.md` | Every claim it's allowed to use, tagged as from your resume, told by you, or an estimate |
| `resume.json` | Your base resume, copied once from the one you already have |
| `resumes/` | Each tailored copy, plus the Word file it uploads |
| `profile.json` | Your targets and filters |
| `rules.md` | Corrections you've made, so they stick |
| `tracker.csv` | Your roles, also used to catch duplicates |
| `watchlist.csv` | Companies it's watching |
| `taste.csv` | What you liked and skipped, and why |

Shortlist writes to only two places: your tracker and your Resumes folder in Google Drive. Everything else it only reads. It keeps the snippets you confirm and never saves raw emails or transcripts.

## Resumes

Shortlist never writes a resume from scratch. At setup it copies the resume you already have. For each role it reorders your bullets, rewrites the ones it touches in Google's XYZ format of what you did, how much and how, swaps in better ones from your facts, and can switch a title to another true title you've listed. It can't add a job or change a company, date, location or your contact details, and a check stops it if it tries.

Every resume comes out in the Harvard layout: centered name and contact, bold underlined section headings, bold company with the location on the right, and italic title with the dates on the right.

## Quality checks

You don't see a resume, note or answer until it passes these:

- Every number and name traces back to your facts file or the job post.
- No em dashes, no stock AI phrases, and no parentheses except around acronyms.
- Nothing from your never-mention list, and nothing that says AI wrote it.
- Notes are 4 sentences or fewer.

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
