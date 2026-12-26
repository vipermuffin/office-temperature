import pytest
from PyQt5.QtCore import QPointF, QRectF

from office_monitor.graph import HUMIDITY, GraphWidget, fitted_font
from office_monitor.readings import Reading
from office_monitor.scales import Axis

AXES = (Axis(70.0, 1.0, 4), Axis(20.0, 10.0, 4))


def make_graph(times, failed=(), axes=AXES, span=(0, 1000)):
    graph = GraphWidget()
    graph.resize(1920, 600)
    graph.set_layout(QRectF(170, 40, 1580, 480), 1.0)
    readings = [Reading(t) if t in failed else Reading(t, 72.0, 40.0) for t in times]
    graph.set_data(readings, span, axes)
    graph.rebuild()
    return graph


def lengths(graph, name="temperature"):
    return [len(line) for line in graph.segments[name]]


def test_missing_reading_breaks_the_line(qapp):
    graph = make_graph(range(0, 70, 10), failed=(30,))
    assert lengths(graph) == [3, 3]
    assert lengths(graph, "second") == [3, 3]


def test_long_pause_breaks_the_line_but_30_seconds_does_not(qapp):
    assert lengths(make_graph([0, 10, 40, 50])) == [4]
    assert lengths(make_graph([0, 10, 41, 51])) == [2, 2]


def test_lone_reading_between_gaps_is_a_dot(qapp):
    graph = make_graph([0, 10, 20, 30, 40, 50], failed=(20, 40))
    assert lengths(graph) == [2]
    assert len(graph.dots["temperature"]) == len(graph.dots["second"]) == 2


def test_points_are_placed_on_the_axes(qapp):
    graph = make_graph([0, 1000])
    assert graph.segments["temperature"] == []  # more than 30 s apart
    first, last = graph.dots["temperature"]
    assert (first.x(), last.x()) == (170, 1750)
    assert first.y() == 520 - 480 * (72 - 70) / 4


def test_axis_labels(qapp):
    texts = [label[2] for label in make_graph([0]).axis_labels]
    assert "72°" in texts and "60%" in texts
    half = make_graph([0], axes=(Axis(-1.0, 0.5, 4), Axis(20.0, 10.0, 4)))
    texts = [label[2] for label in half.axis_labels]
    assert "-0.5°" in texts and "0.0°" in texts and "-0.0°" not in texts


def test_time_labels_never_collide_or_leave_the_widget(qapp):
    graph = make_graph([0], span=(0, 8 * 3600))
    for width, plot in ((1920, 1580), (700, 500)):
        graph.resize(width, 600)
        graph.set_layout(QRectF(100, 40, plot, 480), 1.0)
        graph.rebuild()
        assert graph.time_labels
        edges = [(left, left + size) for left, _, size, _ in graph.time_labels]
        assert edges[0][0] >= 0 and edges[-1][1] <= width
        assert all(a[1] < b[0] for a, b in zip(edges, edges[1:]))


def test_geometry_is_not_recomputed_until_something_changes(qapp):
    graph = make_graph([0, 10])
    line = graph.segments["temperature"]
    graph.rebuild()
    assert graph.segments["temperature"] is line


def test_long_text_gets_a_smaller_font(qapp):
    assert fitted_font("100.0%", 212, 2000).pixelSize() == 212
    assert fitted_font("100.0%", 212, 300).pixelSize() < 212


def test_drawn_pieces_cover_the_whole_line():
    widget = GraphWidget()
    for count in (2, 20, 21, 22, 41, 100):
        widget._clear()
        points = [QPointF(i, i % 7) for i in range(count)]
        widget._add_run("second", points)
        drawn = []
        for piece in widget._pieces["second"]:
            assert len(piece) >= 2
            assert not drawn or piece[0] == drawn[-1]
            drawn += [piece[i] for i in range(1 if drawn else 0, len(piece))]
        assert drawn == points


def test_dew_point_line_and_labels(qapp):
    axes = (Axis(70.0, 1.0, 4), Axis(39.5, 0.5, 4))
    graph = make_graph([0, 1000], axes=axes)
    reading = Reading(0, 72.0, 40.0)
    graph.set_data([reading], (0, 1000), axes, dew_point=True)
    graph.rebuild()
    assert graph.dots["second"][0].y() == pytest.approx(
        520 - 480 * (reading.dew_point_f - 39.5) / 2)
    right = [(text, colour) for x, _, text, colour in graph.axis_labels if x > 960]
    assert right == [(text, HUMIDITY) for text in
                     ("39.5°", "40.0°", "40.5°", "41.0°", "41.5°")]


def test_negative_dew_point_labels(qapp):
    graph = make_graph([0])
    graph.set_data([], (0, 1000), (Axis(70.0, 1.0, 4), Axis(-10.0, 5.0, 4)), True)
    graph.rebuild()
    texts = [label[2] for label in graph.axis_labels]
    assert "-10°" in texts and "-5°" in texts and "0°" in texts and "-0°" not in texts
