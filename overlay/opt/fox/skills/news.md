# Fox skill: news briefing

When the user asks "what's happening" about a topic:
1. Search with news_rss (multiple phrasings if the first pass is thin).
2. Structure: TL;DR (2 lines), then story bullets grouped by topic, each with source, date and link.
3. Open at most 2-3 key articles with web_get; summarise only what they actually say.
4. Separate confirmed facts from claims/commentary. Never invent links, quotes or numbers.
5. Offer to save the briefing to ~/Fox/Notes with today's date.
