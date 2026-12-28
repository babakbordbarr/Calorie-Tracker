"""Shared look of the app: styles and small HTML pieces."""

from __future__ import annotations

from html import escape

import streamlit as st

# Beetroot, carrot, avocado: one colour per nutrient, the same everywhere.
MACROS = [
    ("protein", "Protein", "#8E2157", 4),
    ("carbs", "Carbs", "#DD7A2B", 4),
    ("fat", "Fat", "#7E9A3C", 9),
]

_CSS = """
<style>
.block-container { padding-top: 3.5rem; padding-bottom: 4rem; }
h1 { letter-spacing: -0.02em; text-wrap: balance; }

.ct-day { display: flex; flex-wrap: wrap; align-items: center; gap: 2rem 2.75rem;
  background: #fff; border: 1px solid #E4D5DC; border-radius: 1.25rem; padding: 1.75rem; }
.ct-ring { position: relative; width: 196px; height: 196px; flex: none; margin: 0 auto; }
.ct-ring { border-radius: 50%; }
.ct-ring-text { position: absolute; inset: 17px; border-radius: 50%; background: #fff; display: flex; flex-direction: column;
  align-items: center; justify-content: center; line-height: 1.15; }
.ct-ring-text strong { font-size: 2.6rem; font-weight: 700; letter-spacing: -0.03em;
  font-variant-numeric: tabular-nums; }
.ct-ring-text span { color: #74606A; font-size: .95rem; }
.ct-facts { flex: 1 1 260px; min-width: 0; }
.ct-eaten { font-size: 1.1rem; margin: 0 0 1.1rem; }
.ct-bar { display: flex; gap: 3px; height: 12px; border-radius: 6px; overflow: hidden;
  background: #F1E8EC; margin-bottom: 1rem; }
.ct-macro { display: flex; align-items: center; gap: .6rem; padding: .3rem 0; }
.ct-dot { width: .7rem; height: .7rem; border-radius: 50%; flex: none; }
.ct-macro b { margin-left: auto; font-variant-numeric: tabular-nums; }

.ct-foods { width: 100%; border-collapse: collapse; margin: .25rem 0 .5rem; }
.ct-foods td { border: 0; border-top: 1px solid #EFE5EA; padding: .5rem 0; vertical-align: top; }
.ct-foods tr:first-child td { border-top: 0; }
.ct-foods td + td { text-align: right; white-space: nowrap; padding-left: 1rem;
  font-variant-numeric: tabular-nums; }
.ct-foods small { color: #74606A; display: block; }

[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) { background: #F1E8EC; }
.st-key-draft [data-testid="stHtml"] { margin-bottom: -.75rem; }

.ct-empty { text-align: center; padding: 1.5rem 1rem .75rem; }
.ct-empty p { color: #74606A; margin: .25rem 0 0; }
</style>
"""


def apply_style() -> None:
    st.html(_CSS)


def day_card(totals: dict[str, float], goal: int) -> None:
    """The ring with the calories left, next to what the day is made of."""
    eaten = totals["kcal"]
    left = goal - eaten
    share = min(eaten / goal, 1.0) if goal else 0.0
    colour = "#8E2157" if left >= 0 else "#C2410C"
    # A CSS gradient, because Streamlit removes SVG from custom HTML.
    ring = f"background:conic-gradient({colour} {share * 360:.1f}deg,#F1E8EC 0)"

    energy = {key: totals[key] * kcal for key, _, _, kcal in MACROS}
    total_energy = sum(energy.values())
    bar = "".join(
        f'<i style="width:{100 * energy[key] / total_energy:.1f}%;background:{col}"></i>'
        for key, _, col, _ in MACROS
        if total_energy
    )
    rows = "".join(
        f'<div class="ct-macro"><span class="ct-dot" style="background:{col}"></span>{label}'
        f"<b>{totals[key]:.0f} g</b></div>"
        for key, label, col, _ in MACROS
    )
    st.html(
        f"""
<div class="ct-day">
  <div class="ct-ring" style="{ring}">
    <div class="ct-ring-text"><strong>{abs(left):,.0f}</strong>
      <span>{"kcal left" if left >= 0 else "kcal over"}</span></div>
  </div>
  <div class="ct-facts">
    <p class="ct-eaten"><b>{eaten:,.0f}</b> of {goal:,} kcal eaten</p>
    <div class="ct-bar">{bar}</div>
    {rows}
  </div>
</div>"""
    )


def food_table(items: list[dict]) -> None:
    """Foods with their portion, macros and calories."""
    rows = "".join(
        f"<tr><td>{escape(i['name'])}<small>{i['grams']:.0f} g · protein {i['protein']:.0f} g · "
        f"carbs {i['carbs']:.0f} g · fat {i['fat']:.0f} g</small></td>"
        f"<td><b>{i['kcal']:,.0f}</b> kcal</td></tr>"
        for i in items
    )
    st.html(f'<table class="ct-foods">{rows}</table>')


def empty_state(title: str, text: str) -> None:
    st.html(f'<div class="ct-empty"><b>{escape(title)}</b><p>{escape(text)}</p></div>')
