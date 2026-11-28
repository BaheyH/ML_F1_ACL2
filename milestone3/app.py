"""Streamlit entry point for the Milestone 3 Formula 1 Graph-RAG assistant."""

import streamlit as st


def main() -> None:
    """Render the temporary application shell until feature views are integrated."""
    st.set_page_config(page_title="F1 Graph-RAG Assistant", layout="wide")
    st.title("Formula 1 Graph-RAG Assistant")
    st.info("Milestone 3 scaffold created. Chat and prediction views are pending.")


if __name__ == "__main__":
    main()
