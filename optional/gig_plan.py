"""Local planning only. Running this module prints the optional search library."""
from datetime import date
import json
import re

# Each topic can be searched as hourly and fixed-price work. The last four
# pairs ask for published prices without importing somebody else's rate floor.
_TOPICS = (
    ("content operations", "title", ""),
    ("creative operations", "title", ""),
    ("editorial workflow tooling publishing automation", "keywords", ""),
    ("LLM automation workflows for creative marketing teams", "keywords", ""),
    ("creative technologist", "title", ""),
    ("explainer video", "title", "Design & Creative"),
    ("video producer", "title", ""),
    ("content strategist", "title", ""),
    ("content lead", "title", ""),
    ("technical writing developer tutorials education", "keywords", "Writing"),
    ("documentation", "title", ""),
    ("brand storytelling copywriting creative direction", "keywords", "Writing"),
    ("social media reporting analytics dashboard", "keywords", "Sales & Marketing"),
    ("newsletter", "title", ""),
    ("technical writer", "title", "Writing"),
    ("brand strategist", "title", "Sales & Marketing"),
    ("video producer", "title", "Design & Creative"),
    ("content strategist", "title", "Sales & Marketing"),
)
_RELATED = (
    "editor editing editorial writer writing documentation copywriter copywriting newsletter publishing",
    "brand creative storytelling messaging strategy strategist positioning",
    "content marketing social analytics reporting newsletter SEO",
    "producer production video film explainer motion animation filmmaker",
    "automation tooling workflow workflows technologist operations",
)
_TRIALS = ("customer interview", "product demo", "employer branding", "recurring content",
           "B2B messaging", "customer story", "launch video", "founder content")


def templates():
    """Return a fresh copy of all 37 suggestions, independent of a profile."""
    bank = []
    for index, (term, field, category) in enumerate(_TOPICS, 1):
        for kind in ("hourly", "fixed"):
            q = dict(id=f"seed-{index:02}-{kind}", query=term, field=field, job_type=kind,
                     limit=6 if index == 17 else 3, order="recent")
            if category:
                q["category"] = category
            if index > 14:
                q["published_budget"] = True
            bank.append(q)
    bank.append(dict(id="best-match", query="Best matches", field="best_match",
                     job_type="either", order="relevance", limit=10))
    return bank


def terms(values):
    result = {}
    for value in values if isinstance(values, (list, tuple)) else ():
        if isinstance(value, str) and value.strip():
            term = " ".join(value.split())
            result.setdefault(term.casefold(), term)
    return list(result.values())


def words(text):
    return set(re.findall(r"\w+", text.casefold()))


def searches(profile, today):
    requested = terms(profile.get("gig_queries"))
    profile_terms = terms(terms(profile.get("roles")) + terms(profile.get("skills")))
    chosen = requested or profile_terms
    queries = [dict(id=f"query-{i}", query=text, field="keywords", job_type="either",
                    limit=3, order="recent") for i, text in enumerate(chosen, 1)]
    if requested or not chosen:
        return queries
    interests = words(" ".join(chosen))
    adjacent = set(interests)
    for cluster in _RELATED:
        if words(cluster) & interests:
            adjacent.update(words(cluster))
    matching = [q for q in templates() if q["field"] == "best_match" or words(q["query"]) & adjacent]
    # Rotate two related phrases without removing the exact terms above.
    exact = {term.casefold() for term in chosen}
    trial = [term for term in _TRIALS if words(term) & adjacent and term.casefold() not in exact]
    if trial:
        offset = date.fromisoformat(today).toordinal() % len(trial)
        for term in (trial[offset:] + trial[:offset])[:2]:
            queries.append(dict(id="trial-" + term.lower().replace(" ", "-"), query=term,
                                field="title", job_type="either", limit=3, order="recent"))
    return queries + matching


def build(profile, rows, today):
    """Plan the second pass using the board's evidence date. No I/O or mutations."""
    checked, blocked, candidates = set(), set(), {}
    for row in rows:
        if row.get("kind") != "gig" or not row.get("id"):
            continue
        key = str(row["id"])
        status = str(row.get("status") or "").casefold()
        decision = str(row.get("decision") or "").casefold()
        checks = row.get("checks") or []
        if (row.get("safety") == "hold" or "Safety review" in checks or row.get("gone")
                or decision not in {"", "new", "saved"}
                or status in {"closed", "withdrawn", "expired", "filled", "hold", "removed"}):
            blocked.add(key)
            continue
        source = str(row.get("source") or "").casefold()
        missing = bool(row.get("needs_detail") or status in {"pending", "partial", "unverified"}
                       or "Details pending" in checks)
        if row.get("detail_checked") == today and not missing:
            checked.add(key)
            continue
        direct = source in {"manual", "pasted", "alert", "inbox", "email"} or "alert" in source
        saved = decision == "saved"
        if not (missing or saved or source in {"upwork", "contra"}):
            continue
        seen = str(row.get("seen") or row.get("first") or "")[:10]
        # Old incomplete leads, saved items and direct requests go first. A low
        # score or missing price alone never drops a brief from the plan.
        retry = missing and seen and seen < today
        group = 0 if retry else 1 if saved or direct else 2
        rank = (group, -(row.get("score") or 0), seen, key)
        if key not in candidates or rank < candidates[key]:
            candidates[key] = rank
    reused = sorted(checked - blocked)
    order = sorted(candidates.keys() - blocked - checked, key=candidates.get)
    limit = profile.get("gig_detail_limit")
    if type(limit) is not int or limit < 0:
        limit = len(order) + len(reused)
    slots = max(0, limit - len(reused))
    return dict(queries=searches(profile, today), detail=order[:slots], pending=order[slots:],
                reused=reused, note=(
                    f"Plan for {today}. Search suggestions only. Review these {len(order)+len(reused)} candidates selectively "
                    "today. Reuse confirmed checks. Use detail first, then carry pending IDs forward. "
                    "Stop at any access limit. This plan makes no requests and grants no permission."
                ))


if __name__ == "__main__":
    print(json.dumps(templates(), indent=2, ensure_ascii=False))
