"""Weekly self-improvement: LLM analyses the data, we apply guarded changes to data/strategy.json."""
import datetime as dt, json, re
from .common import ROOT, load_json, save_json, load_videos
from .llm import ask_json
from .bandit import arm_stats, shrunk
from .common import log

SYSTEM = ("You are a YouTube growth analyst for an automated, faceless home-construction explainer channel using cutaway illustrations (US audience, English). "
          "You analyse experiment data and decide what to change. Be concrete and honest about small sample sizes. Output valid JSON only.")
TEXT_DIMS = {"hook_style", "category", "title_style"}
KNOWN_FIXED = {"thumb_style": ["yellow_black", "white_red", "cyan_dark"],
               "visual_style": ["stock_footage", "photo_pan", "kinetic_gradient", "mixed"]}


def slug(s):
    return re.sub(r"[^a-z0-9_]", "", s.lower().replace(" ", "_").replace("-", "_"))[:32]


def raw_avgs(kind, dim, arm, vids):
    vs = [v for v in vids if v["kind"] == kind and str(v["attrs"].get(dim)) == str(arm) and v.get("metrics")]
    if not vs:
        return {}
    n = len(vs)
    g = lambda k: sum((v["metrics"].get(k) or 0) for v in vs) / n
    views = sum((v["metrics"].get("views") or 0) for v in vs)
    return {"avg_views": round(g("views")), "avg_view_pct": round(g("averageViewPercentage"), 1),
            "subs_per_1k": round(sum((v["metrics"].get("subscribersGained") or 0) for v in vs) / views * 1000, 2) if views else 0}


def tables(strat, vids):
    t = {}
    for kind, dims in strat["arms"].items():
        for dim, arms in dims.items():
            st = arm_stats(kind, dim)
            t[f"{kind}.{dim}"] = [{"arm": a, "n": st.get(str(a), [0])[0], "score": round(shrunk(st, a), 3),
                                   **raw_avgs(kind, dim, a, vids)} for a in arms]
    return t


def top_bottom(vids, kind, k=5):
    vs = sorted([v for v in vids if v["kind"] == kind and v.get("score") is not None], key=lambda v: v["score"])
    f = lambda v: {"title": v["title"], "score": v["score"], "attrs": v["attrs"], "metrics": v["metrics"]}
    return {"best": [f(v) for v in vs[-k:][::-1]], "worst": [f(v) for v in vs[:k]]}


def apply(strat, res, vids):
    notes = strat.setdefault("arm_notes", {})
    g = [str(x)[:220] for x in res.get("guidelines", [])][:12]
    if g:
        strat["guidelines"] = g
    strat["banned_topics"] = [str(x)[:60] for x in res.get("banned_topics", strat.get("banned_topics", []))][:20]
    for kind, dims in (res.get("add_arms") or {}).items():
        for dim, items in (dims or {}).items():
            cur = strat["arms"].get(kind, {}).get(dim)
            if cur is None or dim not in TEXT_DIMS or len(cur) >= 9:
                continue
            for it in items[:2]:
                name = slug(it.get("name", "")) if isinstance(it, dict) else slug(str(it))
                if name and name not in cur:
                    cur.append(name)
                    if isinstance(it, dict) and it.get("description"):
                        notes[f"{dim}:{name}"] = str(it["description"])[:200]
                    log.info("added arm %s.%s=%s", kind, dim, name)
    for kind, dims in (res.get("retire_arms") or {}).items():
        for dim, items in (dims or {}).items():
            cur = strat["arms"].get(kind, {}).get(dim)
            if cur is None:
                continue
            st = arm_stats(kind, dim)
            med = sorted(shrunk(st, a) for a in cur)[len(cur) // 2]
            for a in items:
                if a in cur and len(cur) > 3 and st.get(str(a), [0])[0] >= 5 and shrunk(st, a) < med:
                    cur.remove(a)
                    log.info("retired arm %s.%s=%s", kind, dim, a)
    n = sum(v.get("score") is not None for v in vids)
    strat["epsilon"] = round(max(0.15, 0.45 - 0.004 * n), 3)
    return strat


def main():
    strat = load_json("strategy.json", {})
    vids = load_videos()
    scored = [v for v in vids if v.get("score") is not None]
    today = dt.date.today().isoformat()
    report = [f"# Weekly report {today}", f"Scored videos: {len(scored)} / {len(vids)}", ""]
    tb = tables(strat, vids)
    if len(scored) >= 4:
        ctx = {"arm_tables": tb, "short": top_bottom(vids, "short"), "long": top_bottom(vids, "long"),
               "channel_history": load_json("channel_history.json", [])[-30:],
               "insights": load_json("channel_insights.json", {}),
               "current_guidelines": strat.get("guidelines"), "current_arms": strat["arms"]}
        prompt = f"""Here is this week's data for the channel (score = percentile-based blend of views, retention, subs per 1k views, CTR; 0-1):
{json.dumps(ctx, ensure_ascii=False)[:60000]}

Tasks:
1. Find what actually drives views, retention and subscribers (hooks, categories, voices, visual styles, publish hours, title/thumbnail styles, keywords). Mention sample-size caveats.
2. Use search terms and viewer comments to find topics/keywords the audience wants; use retention curves to find where viewers drop and how scripts should change.
3. Rewrite the list of script guidelines (max 12 short, actionable bullets; keep what works, drop what doesn't). These get injected into the script-writing prompt.
4. Optionally propose new arms to test (only for dims hook_style, category, title_style; each {{"name": snake_case, "description": "..."}}), and arms to retire (only clearly weak ones).
5. List banned_topics to avoid (saturated or underperforming).

Return ONLY JSON:
{{"analysis_markdown": "...", "guidelines": ["..."], "add_arms": {{"short": {{"hook_style": []}}, "long": {{"category": []}}}}, "retire_arms": {{"short": {{}}, "long": {{}}}}, "banned_topics": ["..."], "next_week_experiments": ["..."]}}"""
        try:
            res = ask_json(prompt, SYSTEM, temperature=0.5)
            strat = apply(strat, res, vids)
            report += ["## Analysis", res.get("analysis_markdown", ""), "", "## Guidelines now in effect"] + \
                      ["- " + x for x in strat["guidelines"]] + ["", "## Next experiments"] + \
                      ["- " + x for x in res.get("next_week_experiments", [])]
        except Exception as e:  # noqa
            report.append(f"LLM analysis failed: {e}")
    else:
        report.append("Not enough scored videos yet (need 4+). Exploration continues.")
        strat["epsilon"] = 0.45
    report += ["", "## Arm table"]
    for k, rows in tb.items():
        report.append(f"\n**{k}**\n\n| arm | n | score | avg views | view % | subs/1k |\n|---|---|---|---|---|---|")
        for r in rows:
            report.append(f"| {r['arm']} | {r['n']} | {r['score']} | {r.get('avg_views','-')} | {r.get('avg_view_pct','-')} | {r.get('subs_per_1k','-')} |")
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / f"{today}.md").write_text("\n".join(report))
    save_json("strategy.json", strat)
    log.info("optimizer done; epsilon=%s", strat.get("epsilon"))


if __name__ == "__main__":
    main()
