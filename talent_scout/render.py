"""Markdown rendering of a MarketBrief."""
from __future__ import annotations

from .schemas import MarketBrief

_ICON = {"High": "🟢", "Medium": "🟡", "Low": "🔴"}


def render_markdown(b: MarketBrief) -> str:
    L: list[str] = [f"# Talent Market Brief: {b.role}, {b.location}", f"*Generated {b.generated_on}*", ""]
    L += ["## Summary", b.summary, ""]
    L += ["## Hiring outlook", f"**{b.hiring_outlook.rating}** ({_ICON[b.hiring_outlook.confidence]} {b.hiring_outlook.confidence} confidence): {b.hiring_outlook.reason}", ""]
    L += ["## Insights", "| # | Finding | Confidence | Postings behind it |", "|---|---|---|---|"]
    for i, ins in enumerate(b.insights, 1):
        L.append(f"| {i} | {ins.statement.replace('|', '/')} | {_ICON[ins.confidence]} {ins.confidence} | {ins.evidence_postings} |")
    L += ["", "## Recommendations", f"- **Suggested job title:** {b.recommendations.suggested_title}"]
    sb = b.recommendations.salary_band
    if sb:
        L.append(f"- **Salary band (annual, {sb.currency}):** {sb.low:,} to {sb.high:,} (median {sb.median:,}), "
                 f"from {sb.basis_postings} postings that disclose pay")
    if b.recommendations.salary_note:
        L.append(f"  - *{b.recommendations.salary_note}*")
    if b.recommendations.top_skills:
        L.append(f"- **Lead the job description with:** {', '.join(b.recommendations.top_skills)}")
    n = b.run_notes
    L += ["", "## Run notes",
          f"- **Data source:** {n.data_source}",
          f"- **Postings:** {n.postings_fetched} fetched, {n.duplicates_removed} duplicates removed, "
          f"{n.postings_analysed} analysed in {n.batches} batch(es); {n.search_retries} search broadening attempt(s)"]
    if n.questions_and_answers:
        L.append("- **Clarifying questions asked:**")
        for qa in n.questions_and_answers:
            L.append(f"  - Q: {qa['question']}  \n    A: {qa['answer'] or '(no answer)'}")
    else:
        L.append("- **Clarifying questions asked:** none (request was clear)")
    if n.assumptions:
        L.append("- **Assumptions:**")
        L += [f"  - {a}" for a in n.assumptions]
    if n.warnings:
        L.append("- **Warnings:**")
        L += [f"  - {w}" for w in n.warnings]
    L += ["", "*Confidence: High = 30+ postings behind the finding; Medium = 10-29; Low = fewer than 10. "
          "Downgraded one level when the whole sample is under 30 postings, the search had to stop early, "
          "or pay spread is wider than the median.*", ""]
    return "\n".join(L)
