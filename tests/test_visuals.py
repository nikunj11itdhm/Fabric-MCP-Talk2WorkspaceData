import json

from app import visuals

QUERY_RESULT = {
    "executionResult": {
        "tables": [
            {
                "columns": [{"name": "Year"}, {"name": "Sales"}, {"name": "Profit Margin"}],
                "rows": [[2017, 100.0, 0.10], [2018, 300.0, 0.05], [2019, 200.0, 0.08]],
            }
        ]
    }
}


def _datasets():
    return visuals.extract_datasets(json.dumps(QUERY_RESULT))


def test_extract_datasets_ignores_trailing_text():
    raw = json.dumps(QUERY_RESULT) + "\r\nNote: tips about query style that are not JSON."
    assert visuals.extract_datasets(raw) == [
        {
            "columns": ["Year", "Sales", "Profit Margin"],
            "rows": QUERY_RESULT["executionResult"]["tables"][0]["rows"],
        }
    ]


def test_extract_datasets_returns_empty_for_errors_and_empty_tables():
    assert visuals.extract_datasets('{"Status":"error"}') == []
    assert visuals.extract_datasets("not json") == []
    empty = {"executionResult": {"tables": [{"columns": [{"name": "x"}], "rows": []}]}}
    assert visuals.extract_datasets(json.dumps(empty)) == []


def test_kpis_use_real_values_and_skip_unknown_columns():
    spec = [
        {"label": "Total", "dataset": 0, "column": "Sales", "agg": "sum", "format": "currency:$"},
        {"label": "Peak", "dataset": 0, "column": "Sales", "agg": "max"},
        {"label": "Ghost", "dataset": 0, "column": "Not A Column", "agg": "sum"},
    ]
    kpis = visuals._resolve_kpis(spec, _datasets())
    assert [(k["label"], k["value"]) for k in kpis] == [("Total", 600.0), ("Peak", 300.0)]


def test_line_chart_values_come_from_rows_sorted_by_x():
    spec = {"type": "line", "dataset": 0, "x": "Year", "y": ["Sales"], "format": "currency:$"}
    chart = visuals._resolve_chart(spec, _datasets())
    assert chart["labels"] == ["2017", "2018", "2019"]
    assert chart["series"][0]["values"] == [100.0, 300.0, 200.0]


def test_chart_is_dropped_for_unknown_columns_or_single_row():
    assert visuals._resolve_chart({"type": "bar", "dataset": 0, "x": "Nope", "y": ["Sales"]}, _datasets()) is None
    one_row = [{"columns": ["a", "b"], "rows": [["x", 1]]}]
    assert visuals._resolve_chart({"type": "bar", "dataset": 0, "x": "a", "y": ["b"]}, one_row) is None


def test_table_formats_year_columns_as_text():
    spec = {"dataset": 0, "columns": ["Year", "Sales"], "formats": {"Year": "number", "Sales": "currency:$"}}
    table = visuals._resolve_table(spec, _datasets())
    assert [c["format"] for c in table["columns"]] == ["text", "currency:$"]
    assert len(table["rows"]) == 3
