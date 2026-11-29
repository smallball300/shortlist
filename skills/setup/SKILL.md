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

2. **Get the Firecrawl key.** Shortlist needs Firecrawl to find companies and read VC job boards. If the Firecrawl MCP server isn't connected, have the user grab a free key at firecrawl.dev and add the server, then keep going.

3. **Write the facts file** (`facts.md`) in this format:

   ```
   # Facts
   ## Experience
   - [R] Company | Title | 2021-03 to 2024-06
   - [R] One bullet, copied as written, numbers included.
   ## Terms
   Tools, certifications, schools, products
   ```

   Tag each bullet `[R]` if it came from the resume or LinkedIn, `[U]` if the user told you, or `[E]` if it's your estimate. Copy, don't improve. Never add a number, name or claim that isn't in the source.

4. **Work out the profile** (`profile.json`) from the facts and any connector that's already on: Claude memory or project notes, email, calendar, a note taker, an existing tracker. Don't ask the user to connect anything new.

   ```json
   {"role_families": [], "min_years": 0, "max_years": 6, "excluded_title_words": ["director","vp","head of","chief","principal"],
    "former_employers": [], "never_mention": [], "max_posting_age_days": 30, "shot_threshold": 50,
    "work_mode": [], "cities": [], "salary_floor": null, "industries": [], "stages": [], "tracker": "csv"}
   ```

   - Role families are what they've done, plus 1 or 2 nearby families marked as suggestions.
   - Stage and size match where they've worked.
   - Former employers are every company in the facts file.

5. **Show one confirm screen.** List what you worked out as short lines, with pickers where your tool has them. Don't turn it into open questions. The user fixes anything in one reply. Only ask these two, and only if nothing answered them already:
   - work mode, meaning remote, hybrid or on-site, and which cities
   - salary floor

6. **Set up the tracker** wherever the user already has a connector: Notion, Google Sheets or both. If neither is connected, use the local CSV and tell them they can move it later. Run `shortlist tracker schema` for the columns.
   - In Notion, create a database with the `notion` properties and a board view by Status.
   - In Google Sheets, create a sheet with `sheets_header` as a frozen header row, `sheets_validation` as dropdowns, and filters on.
   - If they already have a tracker, import its rows with `shortlist tracker upsert` so those roles never come up again.

7. **Run find-roles right away.** The first thing the user sees after confirming should be 3 to 5 roles.

## Later, not now

These wait until a step needs them:

- Stories come from a note taker or email the first time tailor or answer needs one.
- Email lookup gets set up the first time reach-out runs.
- The voice sample comes from sent email or the first note the user edits.
- The never-mention list starts empty and grows from corrections.

## Rules

- Read from connectors and never write to them. Firecrawl is the only one that's required.
- Never store raw emails or transcripts. Keep only the snippets the user confirms, each with a pointer to where it came from.
- If something will end up in front of an employer, ask instead of guessing.
