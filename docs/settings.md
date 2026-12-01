# Settings and defaults

Shortlist started as one person's job search setup, and the first version showed it. The filter assumed an early-career individual contributor in US healthcare, and numbers like "3 to 5 roles" and "every 2 weeks" were written straight into the skill files. This doc covers how settings work now and why.

## Three kinds of hard-coded value

Every literal in the code and skills falls into one of three groups, and each group is handled differently.

| Kind | Examples | Where it lives |
| --- | --- | --- |
| Assumptions about the user | seniority, whether they manage people, industry, country, city, currency | Worked out from the user's own `facts.md` and `resume.json` by `shortlist profile derive`. The user confirms them on one screen. |
| Tuning numbers | roles per run, posting age, check-in days, note length, page cap | `shortlist/config.py`, with a default. Skills name the setting, never the number. |
| Product rules | banned phrases, no em dashes, one role per company, never send or submit | `shortlist/rules.py`. Users can add to them in `rules.md`, not turn them off. |

Score penalties and level thresholds in `shortlist/filters.py` are a fourth, smaller group: named engine constants. They describe job postings in general, not any one user, so they aren't settings.

## How settings work

- `shortlist/config.py` is the only place a setting and its default are defined. `shortlist profile schema` prints them all.
- `profile.json` holds only what setup worked out or the user chose. Defaults are filled in at load time, so changing a default reaches existing users.
- A value the user set is never rewritten, including when the profile format changes. A profile from before this change that says 30 days keeps 30, even though the default is now 14.
- An unknown key gets a warning that names the closest real one, so `roles_per_rnu` points you to `roles_per_run`.
- `shortlist profile derive` returns each derived value with the reason for it, so the confirm screen can show why.

## Keeping numbers out of the skills

`tools/skilllint.py` runs in CI. It fails when a skill or the README:

- states a tuning number ("3 to 5 roles", "7 days", "--limit 5") without naming the setting it comes from
- names a setting that doesn't exist
- pastes profile JSON instead of calling `shortlist profile schema`

A line can state a default as long as it names the setting, like "5 by default (`roles_per_run`)". Quoted examples and code blocks are skipped.

## Adding a setting

1. Add it to `PROFILE_SCHEMA` in `shortlist/config.py` with a default, its types and a one-line description.
2. Read it with `config.get(profile, "<key>")`.
3. In skills, refer to it as "the `<key>` setting".
4. If it can be worked out from the user's facts, add that to `shortlist/derive.py` with a reason.

## Tradeoffs

- **Standard library only, Python 3.10 and up.** No pydantic, no YAML. The plugin installs into environments we don't control.
- **One resume layout.** Font, size and page cap are settings. A template system isn't.
- **No currency conversion.** Pay in a currency other than the user's is noted, not converted with a guessed rate.
- **Three job boards.** Ashby, Greenhouse and Lever sit in one registry in `shortlist/ats.py`, so adding another is one entry.
- **Scoring weights aren't user settings.** They're named and commented, but exposing them would make results hard to reason about.

## Tests

Three test personas that have nothing in common run through the filter: a healthcare implementation lead, a fintech engineering manager in Austin, and a junior operations analyst in London paid in pounds. A golden copy of the resume XML checks that the default layout didn't change. A resume-only setup runs end to end through the CLI.
