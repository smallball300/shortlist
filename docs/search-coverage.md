# Search coverage: Firecrawl vs built-in search

Shortlist finds roles by running site-scoped web searches against each supported job board, then reading the boards it finds through their free public APIs. Firecrawl is optional. This note shows what it adds, so the recommendation in the README rests on data.

## Method

- One test search: healthcare implementation and deployment roles.
- 6 queries, the same pattern find-roles uses: `site:<board> <role family> healthcare` for Ashby, Greenhouse and Lever, times "implementation manager" and "deployment strategist".
- Firecrawl search at 20 results per query, against Claude's built-in web search (about 20 links per query).
- The unit counted is a distinct company job board on one of the three supported sites, since Shortlist reads whole boards. Aggregator pages don't count.
- A "good match" is a healthcare company hiring for implementation or deployment. That call was made by hand from titles and snippets, not by the filter.
- Run on Dec 1 2026.

## Results

| Query | Firecrawl boards (good matches) | Built-in boards (good matches) |
| --- | --- | --- |
| Ashby, implementation manager | 3 (3) | 0 (0) |
| Greenhouse, implementation manager | 17 (9) | 7 (7) |
| Lever, implementation manager | 16 (5) | 6 (4) |
| Ashby, deployment strategist | 16 (10) | 0 (0) |
| Greenhouse, deployment strategist | 14 (0) | 5 (2) |
| Lever, deployment strategist | 10 (0) | 0 (0) |
| **Total, distinct** | **76 (about 27)** | **18 (about 13)** |

Only 3 boards showed up in both.

## What it shows

1. **Firecrawl found about 4x the boards and about 2x the good matches.** An earlier informal comparison suggested a much bigger gap. This run didn't reproduce it.
2. **The whole gap in good matches is Ashby.** Built-in search ignored `site:jobs.ashbyhq.com` on both queries and returned nothing from Ashby. Firecrawl returned 13 good Ashby boards. A lot of early-stage AI companies post there.
3. **Most of Firecrawl's extra volume was off target.** On the deployment queries it returned large non-healthcare companies. That's why the filter now uses the profile's `industries`.
4. **The two sources barely overlap,** so with a key, find-roles runs both.

## What changed because of it

- Firecrawl moved from required to recommended.
- Without a key, find-roles takes company names from everything else it found and checks their likely Ashby boards (`shortlist ats guess --only ashby`).
- The once-a-day note to users without a key leads with Ashby coverage and says it comes from one test.
- `board_from_url` now accepts Ashby boards with a space in the name. Four postings in this test had been silently dropped because of it.

## Limits

- One search, 6 queries. Other fields may look different.
- Search results only. Roles that survive the filter weren't counted, and neither was speed.
- Firecrawl credit use was 4 credits per 20-result search. Whether a full run fits in Firecrawl's free tier wasn't confirmed.
- Results drift as postings open and close.
