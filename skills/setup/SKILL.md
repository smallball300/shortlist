---
name: setup
description: Set up Shortlist for a job seeker from one input, a LinkedIn URL or a resume. Use when the user installs Shortlist, says "set me up", "start my job search", or any other Shortlist skill finds no profile yet.
---

# Setup

The intake is the barrier to entry. Ask for one thing, work out the rest, and get the user to their first roles in under 5 minutes.

The CLI is `python3 <plugin root>/bin/shortlist`, and the plugin root is two folders up from this file. It's written as `shortlist` below. User files go in the folder `shortlist paths` prints, never inside the plugin folder.

## Steps

1. **Ask for one input.** "Paste your LinkedIn URL or drop in your resume." That's it for now.
   - For a LinkedIn URL, read it through the user's own signed-in browser first, such as Claude in Chrome, then through any profile-data tool they've already connected. If neither works, ask for the resume. LinkedIn blocks plain fetching, so don't bother trying it.
   - For a resume, read the PDF or DOCX.
   - If you get both, use both. The resume usually has the numbers.

2. **Check for Firecrawl, but don't stop for it.** If the Firecrawl MCP server is connected, Shortlist uses it for search. If it isn't, keep going with your own web search. find-roles explains what a key adds after the user has seen their first roles.

3. **Write the facts file** (`facts.md`) in this format:

   ```
   # Facts
   Name: First Last
   ## Experience
   - [R] Company | Title | 2021-03 to 2024-06
   - [R] One bullet, copied as written, numbers included.
   ## Terms
   Tools, certifications, schools, products
   ```

   Put the user's name on the `Name:` line so the gate knows it. Tag each bullet `[R]` if it came from the resume or LinkedIn, `[U]` if the user told you, or `[E]` if it's your estimate. Copy, don't improve. Never add a number, name or claim that isn't in the source.

   Then save the **base resume** as `resume.json` in the format at the top of `<plugin root>/shortlist/resume.py`. Copy the user's current resume exactly: same jobs, titles, dates, locations, bullets, section order, contact lines and education. Tailoring only ever fine-tunes this copy, so don't rewrite anything here. If the user gave only a LinkedIn URL, build it from the profile and show it on the confirm screen so they can fix it once. Every resume comes out in the Harvard layout: centered name and contact, bold underlined section headings, bold company with the location on the right, italic title with the dates on the right.

4. **Work out the profile** (`profile.json`) from the facts and any connector that's already on: Claude memory or project notes, email, calendar, a note taker, an existing tracker. Don't ask the user to connect anything new.
   - `shortlist profile schema` lists every setting, its default and what it does. Don't copy defaults into `profile.json`. Write only what you worked out or the user chose, so later default changes still reach them.
   - `shortlist profile derive` works out level, whether they manage people, and their country and city from `facts.md` and `resume.json`, with a reason for each. Show those reasons on the confirm screen.
   - Role families are what they've done, plus 1 or 2 nearby families marked as suggestions.
   - Industries are where they've worked. List the words a posting in that industry would use, synonyms included, since the filter matches on them.
   - Stages match where they've worked.
   - Former employers are every company in the facts file.
   - Run `shortlist profile validate` once it's written.

5. **Show one confirm screen.** List what you worked out as short lines, with pickers where your tool has them. Don't turn it into open questions. The user fixes anything in one reply. Only ask these two, and only if nothing answered them already:
   - work mode, meaning remote, hybrid or on-site, and which cities
   - salary floor

6. **Set up the tracker** wherever the user already has a connector: Notion, Google Sheets or both. If neither is connected, use the local CSV and tell them they can move it later. Run `shortlist tracker schema` for the columns.
   - In Notion, create a database with the `notion` properties and a board view by Status.
   - In Google Sheets, create a sheet with `sheets_header` as a frozen header row, `sheets_validation` as dropdowns, and filters on.
   - If they already have a tracker, import its rows with `shortlist tracker upsert` so those roles never come up again.
   - If Google Drive is connected, create a "Resumes" folder in it, or reuse one with that name, and save its ID in `profile.json` as `resume_folder_id`. Don't ask, just tell them it's there.

7. **Run find-roles right away.** The first thing the user sees after confirming should be their first roles, as many as the `roles_per_run` setting allows.

## Later, not now

These wait until a step needs them:

- Stories come from a note taker or email the first time tailor or answer needs one.
- Email lookup gets set up the first time reach-out runs.
- The voice sample comes from sent email or the first note the user edits.
- The never-mention list starts empty and grows from corrections.

## Rules

- Only write to the tracker and the Resumes folder. Read everything else. No connector is required. Firecrawl is recommended.
- Never store raw emails or transcripts. Keep only the snippets the user confirms, each with a pointer to where it came from.
- If something will end up in front of an employer, ask instead of guessing.
