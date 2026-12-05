"""Accessible chart figures and house tables in the Streamlit reader."""

import base64
from html import escape

from reportlab.graphics import renderSVG
import streamlit as st

from astai.chart_layout import BODY_KEY, ORIENTATION, SIGN_KEY, chart_drawing, house_rows
from astai.presentation import D1_MARKER_KEY


def chart_image(chart):
    svg = renderSVG.drawToString(chart_drawing(chart))
    payload = base64.b64encode(svg if isinstance(svg, bytes) else svg.encode()).decode("ascii")
    label = escape(f"{chart.code} Whole Sign chart, North Indian layout, ascendant in {chart.ascendant}.", quote=True)
    st.markdown(f'<img src="data:image/svg+xml;base64,{payload}" alt="{label}" '
                'style="width:100%;max-width:360px">', unsafe_allow_html=True)
    if chart.code == "D1":
        st.caption(D1_MARKER_KEY if chart.planet_markers is not None else "D1 planetary markers unavailable.")


def show_diagram(chart):
    chart_image(chart)
    st.caption(ORIENTATION)
    st.caption(SIGN_KEY)
    st.caption(BODY_KEY)
    st.table(house_rows(chart))


def show_report_charts(charts, codes):
    by_code = {chart.code: chart for chart in charts}
    for column, code in zip(st.columns(len(codes)), codes):
        with column:
            if code in by_code:
                chart_image(by_code[code])
            else:
                st.caption(f"{code} · Complete house placements are unavailable in this revision.")
    with st.expander("Chart key and house tables · " + ", ".join(codes)):
        st.write(ORIENTATION)
        st.caption(SIGN_KEY)
        st.caption(BODY_KEY)
        for code in codes:
            if code in by_code:
                st.write(code)
                st.table(house_rows(by_code[code]))
