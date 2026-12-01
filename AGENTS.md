# Working on AstAI

- Use the accepted predecessor branch in [the feature plan](docs/plan/feature-prompts.md). Record the base SHA and finish the requested feature before starting the next.
- Install on Python 3.11 with `python -m pip install -e ".[dev]"`. Run `python -m pytest -q` at the base and again on the feature tip. Exercise UI changes through `streamlit run streamlit_app.py` or the Streamlit AppTest entry point.
- Keep calculator API compatibility. For report facts, project one completed ChartResponse and cite its fields, methodology and audit codes. Keep Whole Sign, Sripati and Placidus distinct. See [the evidence contract](docs/CHART_EVIDENCE.md) when changing a projection.
- Follow [fixture provenance](tests/fixtures/README.md) for reference values. Use fictional inputs for replay and privacy checks. Report the actual backend, test commands, uncovered capabilities and review evidence with each handoff.
