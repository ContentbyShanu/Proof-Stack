"""PNG chart renderers for ProofStack.

Every function returns a base64-encoded PNG string that can be shown with
``ft.Image(src_base64=...)``. Charts are drawn with Pillow (already installed
as a ReportLab dependency), so they need no extra chart libraries. A chart
with the same inputs is drawn only once and then served from memory.
"""

from app.charts import basic, graphs
from app.memo import memoize

# Each chart type keeps its own recent results.
_cached = memoize(maxsize=48)

donut = _cached(basic.donut)
gauge_ring = _cached(basic.gauge_ring)
line_trend = _cached(basic.line_trend)
run_history = _cached(basic.run_history)
sparkline = _cached(basic.sparkline)
stacked_area = _cached(basic.stacked_area)
stacked_columns = _cached(basic.stacked_columns)
theme_preview = _cached(basic.theme_preview)

blast_radius = _cached(graphs.blast_radius)
calendar_heatmap = _cached(graphs.calendar_heatmap)
force_layout = _cached(graphs.force_layout)
heatmap = _cached(graphs.heatmap)
layered_flow = _cached(graphs.layered_flow)
network_graph = _cached(graphs.network_graph)
pipeline = _cached(graphs.pipeline)
sankey = _cached(graphs.sankey)
sunburst = _cached(graphs.sunburst)
treemap = _cached(graphs.treemap)

__all__ = [
    "donut",
    "gauge_ring",
    "line_trend",
    "run_history",
    "sparkline",
    "stacked_area",
    "stacked_columns",
    "theme_preview",
    "blast_radius",
    "calendar_heatmap",
    "force_layout",
    "heatmap",
    "layered_flow",
    "network_graph",
    "pipeline",
    "sankey",
    "sunburst",
    "treemap",
]
