"""The temperature and humidity or dew point graph, plus the fonts and colours shared."""
from functools import lru_cache

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QPainter, QPen,
                         QPolygonF)
from PyQt5.QtWidgets import QApplication, QWidget

from . import scales

BACKGROUND = QColor("#191919")
TEXT = QColor("#efefef")
GREY = QColor("#9c9c9c")
TEMPERATURE = QColor("#e76624")
HUMIDITY = QColor("#338ced")
_GRIDLINE = QColor("#383838")
_BASELINE = QColor("#5a5a5a")

GAP_SECONDS = 30  # a longer pause between readings breaks the line
# Qt takes about 8 times longer to draw 8 hours as one polyline than in short pieces,
# which matters on a Pi Zero. The pieces share their end points, so no join shows.
_PIECE_POINTS = 20
_FAMILIES = ("Nunito Sans", "Helvetica Neue", "DejaVu Sans")


@lru_cache(maxsize=None)
def font_family() -> str:
    installed = set(QFontDatabase().families())
    return next((f for f in _FAMILIES if f in installed), QApplication.font().family())


def font(pixels: float, weight: int = QFont.Normal) -> QFont:
    result = QFont(font_family())
    result.setPixelSize(max(1, int(round(pixels))))
    result.setWeight(weight)
    return result


def fitted_font(text: str, pixels: float, width: float,
                weight: int = QFont.Normal) -> QFont:
    """The font at the given size, or smaller if the text would be wider than width."""
    result = font(pixels, weight)
    while (result.pixelSize() > 8
           and QFontMetricsF(result).horizontalAdvance(text) > width):
        result.setPixelSize(result.pixelSize() - 2)
    return result


def _degrees(value: float, step: float) -> str:
    decimals = 0 if step == int(step) else 1
    return "%.*f°" % (decimals, value + 0.0)  # + 0.0 turns -0.0 into 0.0


class GraphWidget(QWidget):
    """Draws whatever set_data() was last given. Geometry is worked out only when
    the data or the size has changed, at the next paint."""

    def __init__(self, parent: QWidget = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.on_painted = None  # called after each paint
        self._data = None  # (readings, (start, end), axes, dew_point)
        self._plot = QRectF()
        self._scale = 1.0
        self._dirty = True
        self._clear()

    def _clear(self) -> None:
        # "second" is whichever of humidity and dew point is being graphed.
        self.segments = {"second": [], "temperature": []}  # lists of polylines
        self.dots = {"second": [], "temperature": []}  # lone readings
        self._pieces = {"second": [], "temperature": []}  # segments cut up to draw
        self.axis_labels = []  # (x, baseline, text, colour)
        self.time_labels = []  # (x of left edge, baseline, width, text)
        self._gridlines = []  # y positions, bottom first
        self._tick_marks = []  # x positions

    def set_layout(self, plot: QRectF, scale: float) -> None:
        """The plot area in this widget's coordinates, and the text scale."""
        self._plot, self._scale = QRectF(plot), scale
        self._dirty = True
        self.update()

    def set_data(self, readings, time_range, axes, dew_point: bool = False) -> None:
        """axes are (temperature, second), the second being for humidity, or for dew
        point if dew_point is true."""
        self._data = (readings, time_range, axes, dew_point)
        self._dirty = True
        self.update()

    def rebuild(self) -> None:
        if not self._dirty:
            return
        self._dirty = False
        self._clear()
        if self._data is None or self._plot.isEmpty():
            return
        readings, (start, end), (temp_axis, second_axis), dew_point = self._data
        plot, s = self._plot, self._scale
        metrics = QFontMetricsF(font(44 * s))
        middle = metrics.capHeight() / 2
        x_per_second = plot.width() / (end - start)

        intervals = temp_axis.intervals
        self._gridlines = [plot.bottom() - plot.height() * i / intervals
                           for i in range(intervals + 1)]
        for y, temp, second in zip(self._gridlines, temp_axis.ticks(),
                                   second_axis.ticks()):
            text = _degrees(temp, temp_axis.step)
            x = plot.left() - 24 * s - metrics.horizontalAdvance(text)
            self.axis_labels.append((x, y + middle, text, TEMPERATURE))
            text = (_degrees(second, second_axis.step) if dew_point
                    else "%.0f%%" % (second + 0.0))
            # Pulled in if need be, to stay 40 px from the edge of the screen.
            x = min(plot.right() + 22 * s,
                    self.width() - 40 * s - metrics.horizontalAdvance(text))
            self.axis_labels.append((x, y + middle, text, HUMIDITY))

        right_of_last = float("-inf")
        for when, text in scales.time_ticks(start, end):
            x = plot.left() + (when - start) * x_per_second
            self._tick_marks.append(x)
            width = metrics.horizontalAdvance(text)
            left = x - width / 2
            if left < right_of_last + 12 * s or left < 0 or left + width > self.width():
                continue
            self.time_labels.append((left, plot.bottom() + 62 * s, width, text))
            right_of_last = left + width

        for name, attribute, axis in (("temperature", "temp_f", temp_axis),
                                      ("second", "dew_point_f" if dew_point
                                       else "humidity", second_axis)):
            y_per_unit = plot.height() / (axis.high - axis.low)
            run, previous = [], None
            for reading in readings:
                value = getattr(reading, attribute)
                if run and (value is None or reading.time - previous > GAP_SECONDS):
                    self._add_run(name, run)
                    run = []
                if value is not None:
                    run.append(QPointF(
                        plot.left() + (reading.time - start) * x_per_second,
                        plot.bottom() - (value - axis.low) * y_per_unit))
                    previous = reading.time
            if run:
                self._add_run(name, run)

    def _add_run(self, name: str, points: list) -> None:
        if len(points) == 1:
            self.dots[name].append(points[0])
        else:
            self.segments[name].append(QPolygonF(points))
            for i in range(0, len(points) - 1, _PIECE_POINTS):
                self._pieces[name].append(QPolygonF(points[i:i + _PIECE_POINTS + 1]))

    def resizeEvent(self, event) -> None:
        self._dirty = True

    def paintEvent(self, event) -> None:
        self.rebuild()
        painter = QPainter(self)
        painter.fillRect(self.rect(), BACKGROUND)
        s, plot = self._scale, self._plot
        line = max(1.0, round(2 * s))
        for index, y in enumerate(self._gridlines):
            painter.fillRect(QRectF(plot.left(), y - line / 2, plot.width(), line),
                             _GRIDLINE if index else _BASELINE)
        for x in self._tick_marks:
            painter.fillRect(QRectF(x - line / 2, plot.bottom(), line, 12 * s), _BASELINE)

        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.TextAntialiasing)
        painter.setFont(font(44 * s))
        for x, y, text, colour in self.axis_labels:
            painter.setPen(colour)
            painter.drawText(QPointF(x, y), text)
        painter.setPen(TEXT)
        for x, y, _, text in self.time_labels:
            painter.drawText(QPointF(x, y), text)

        width = 4 * s
        painter.setClipRect(plot.adjusted(-width, -width, width, width))
        for name, colour in (("second", HUMIDITY), ("temperature", TEMPERATURE)):
            painter.setPen(QPen(colour, width, Qt.SolidLine, Qt.RoundCap, Qt.BevelJoin))
            painter.setBrush(Qt.NoBrush)
            for polyline in self._pieces[name]:
                painter.drawPolyline(polyline)
            painter.setPen(Qt.NoPen)
            painter.setBrush(colour)
            for point in self.dots[name]:
                painter.drawEllipse(point, width, width)
        painter.end()
        if self.on_painted:
            self.on_painted()
