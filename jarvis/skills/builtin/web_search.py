"""Skill: search the web / a site by opening the default browser."""
from __future__ import annotations

import urllib.parse
import webbrowser
from typing import Any

from ..base import Skill, SkillContext, SkillResult

# Per-site search URL templates. {q} is replaced with the URL-encoded query.
_ENGINES = {
    "google": "https://www.google.com/search?q={q}",
    "youtube": "https://www.youtube.com/results?search_query={q}",
    "github": "https://github.com/search?q={q}",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search={q}",
}


class WebSearchSkill(Skill):
    name = "web_search"
    description = (
        "Search the web (or a specific site like YouTube, GitHub, Wikipedia) by "
        "opening the results in the default browser. Use for 'search X for Y', "
        "'look up Y', 'find Y on YouTube', etc."
    )
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "What to search for."},
            "site": {
                "type": "string",
                "enum": sorted(_ENGINES),
                "description": "Which site to search. Defaults to google.",
            },
        },
        "required": ["query"],
    }

    def execute(self, args: dict[str, Any], ctx: SkillContext) -> SkillResult:
        query = str(args.get("query", "")).strip()
        if not query:
            return SkillResult.failure("No search query was provided.")
        site = str(args.get("site", "google")).lower()
        template = _ENGINES.get(site, _ENGINES["google"])
        url = template.format(q=urllib.parse.quote_plus(query))
        try:
            webbrowser.open(url)
            return SkillResult.success(f"Searching {site} for '{query}'.", url=url)
        except Exception as exc:  # webbrowser rarely fails, but be safe
            return SkillResult.failure(f"Couldn't open the browser: {exc}")
