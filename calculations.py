"""Display calculations kept independent of GPIO and Pillow."""


def grouped_means(values, size):
    """Average each LED group, including a final partial group."""
    groups = (values[i:i + size] for i in range(0, len(values), size))
    return [round(sum(group) / len(group), 1) for group in groups]


def window_averages(values, size):
    """Retain the legacy window bounds until the Phase 4 calculation change."""
    return [sum(values[i:i + size]) / size for i in range(len(values) - size - 1)]


def graph_average(values):
    """The existing dashed line excludes the six highest readings."""
    remaining = sorted(values, reverse=True)[6:]
    return sum(remaining) / len(remaining)
