"""Local, credential-free Streamlit review of the 270 Groq graph answers."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
import streamlit.components.v1 as components

from milestone3.evaluation.full_qa_review import (
    assigned_items, item_key, load_groq_items, load_ratings, rating_path, save_rating,
)


def _default_index(options: list[object], value: object) -> int:
    return options.index(value) if value in options else 0


def main() -> None:
    st.set_page_config(page_title="Graph answer review", layout="wide")
    st.title("Graph answer review")
    st.caption("270 real LLM answers · 135 assigned to each rater · no overlap")
    st.write("Choose your assigned rater number. Each person scores 135 distinct "
             "answers; progress saves separately. "
             "Model and prompt-style identities are hidden during review.")

    try:
        all_items = load_groq_items()
        rater = st.selectbox("Rater", (1, 2))
        items = assigned_items(all_items, rater)
        path = rating_path(rater)
        ratings = load_ratings(path, items)
    except (OSError, KeyError, ValueError) as exc:
        st.error(f"Review data could not be loaded: {exc}")
        return

    st.progress(len(ratings) / len(items), text=f"Rater {rater}: {len(ratings)} of {len(items)} complete")
    st.caption(f"{len(items) - len(ratings)} answers remain. A question can appear more than once "
               "because different models and prompt styles produced separate answers.")
    case_order: dict[str, int] = {}
    for position, item in enumerate(items):
        case_order.setdefault(item["case_id"], position)
    ordered = sorted(items, key=lambda item: (
        case_order[item["case_id"]],
        hashlib.sha256(f"{rater}:{item_key(item)}".encode()).hexdigest(),
    ))
    assignment_position = {item_key(item): position for position, item in enumerate(ordered, 1)}
    variants_by_case: dict[str, list[str]] = {}
    for item in ordered:
        variants_by_case.setdefault(item["case_id"], []).append(item_key(item))
    variant_position = {
        key: (position, len(keys))
        for keys in variants_by_case.values()
        for position, key in enumerate(keys, 1)
    }
    show_completed = st.checkbox("Show completed answers for correction", value=False)
    save_seq = int(st.session_state.get("review_save_seq", 0))
    pending_key = st.session_state.pop(f"review_next_key_{rater}_{show_completed}", None)
    just_saved = bool(st.session_state.pop("review_just_saved", False))

    available = [item for item in ordered if show_completed or item_key(item) not in ratings]
    if not available:
        if just_saved:
            st.toast(f"Saved ({len(ratings)}/{len(items)}) — review complete!")
        st.success("All 135 assigned answers have been rated by this rater.")
        if path.exists():
            st.download_button("Download my ratings", path.read_bytes(),
                               file_name=path.name, mime="application/json")
        return

    if just_saved:
        st.toast(f"Saved ({len(ratings)}/{len(items)}) — loaded next answer.")
        components.html(
            """<script>
            (function() {
              try {
                var doc = window.parent.document;
                var containers = doc.querySelectorAll('[data-testid="stAppViewContainer"], section.main');
                containers.forEach(function(el) { el.scrollTo({top: 0, behavior: 'auto'}); });
                window.parent.scrollTo(0, 0);
              } catch (e) {}
            })();
            </script>""",
            height=0,
        )

    by_key = {item_key(item): item for item in available}
    keys = list(by_key)
    default_idx = keys.index(pending_key) if pending_key in keys else 0
    selected = st.selectbox(
        "Answer to review", keys,
        index=default_idx,
        format_func=lambda key: f"Remaining {keys.index(key) + 1}/{len(keys)} · "
                                f"{by_key[key]['question'][:60]} "
                                f"(answer {variant_position[key][0]}/{variant_position[key][1]})",
        key=f"review_picker_{rater}_{save_seq}_{show_completed}",
    )
    item = by_key[selected]
    previous = ratings.get(selected, {})
    st.subheader(item["question"])
    version, versions = variant_position[selected]
    st.caption(f"Answer version {version} of {versions} for this question · "
               f"assigned answer {assignment_position[selected]} of {len(items)} · "
               f"intent: {item['intent']}")
    left, right = st.columns(2)
    with left:
        st.markdown("**Retrieved graph rows**")
        with st.container(height=280):
            st.json(item["retrieved_rows"], expanded=True)
        st.markdown("**Data scope**")
        st.write(item["scope"])
    with right:
        st.markdown("**Answer**")
        st.markdown(item["answer"])

    with st.expander("Rating rules", expanded=False):
        st.write("Fluency: 1 unreadable, 2 difficult, 3 understandable but awkward, "
                 "4 clear, 5 clear and natural. "
                 "Causal language: choose Yes only if the answer claims that a "
                 "factor caused a driver's race result, such as 'starting first "
                 "caused the podium finish.' Choose No for reported results, "
                 "data sources, calculations, or statements about what the "
                 "model relied on. Most graph answers may be No; do not force "
                 "a Yes. Add a note when useful.")

    with st.form(f"rating_form_{rater}_{selected}"):
        yes_no = ["", "yes", "no"]
        fluency_options: list[object] = ["", 1, 2, 3, 4, 5]
        fluency = st.selectbox("Fluency (1–5)", fluency_options,
                               index=_default_index(fluency_options, previous.get("fluency")))
        causal = st.selectbox("Causal language (claims a cause of a race result?)", yes_no,
                              index=_default_index(yes_no, previous.get("causal_language")))
        notes = st.text_area("Optional review notes", value=previous.get("notes", ""))
        submitted = st.form_submit_button("Save and continue", type="primary")
    if submitted:
        try:
            save_rating(path, items, ratings, item, {
                "fluency": fluency, "causal_language": causal, "notes": notes,
            })
        except (OSError, ValueError) as exc:
            st.error(str(exc))
        else:
            curr_idx = keys.index(selected)
            if show_completed:
                next_key = keys[(curr_idx + 1) % len(keys)] if len(keys) > 1 else selected
            else:
                remaining_after = [k for k in keys if k != selected]
                next_key = (
                    keys[curr_idx + 1]
                    if curr_idx + 1 < len(keys)
                    else (remaining_after[0] if remaining_after else None)
                )
            st.session_state[f"review_next_key_{rater}_{show_completed}"] = next_key
            st.session_state["review_save_seq"] = save_seq + 1
            st.session_state["review_just_saved"] = True
            st.rerun()


if __name__ == "__main__":
    main()
