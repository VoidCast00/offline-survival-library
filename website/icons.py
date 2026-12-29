"""Small line drawings for the menu and the sections. Drawn for this project, no outside files."""
LINES = {
    'alert': 'M12 3.5 2.5 20h19zM12 10v4.5M12 17.2v.1',
    'book': 'M12 6.5c-2-1.5-5-2-8.5-2V18c3.5 0 6.5.5 8.5 2 2-1.5 5-2 8.5-2V4.5c-3.5 0-6.5.5-8.5 2zM12 6.5V20',
    'search': 'M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0zM15.3 15.3 20.5 20.5',
    'map': 'M9 4 3 6.5V20l6-2.5 6 2.5 6-2.5V4l-6 2.5zM9 4v13.5M15 6.5V20',
    'globe': 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM3 12h18M12 3c2.7 2.7 3.7 5.7 3.7 9s-1 6.3-3.7 9c-2.7-2.7-3.7-5.7-3.7-9S9.3 5.7 12 3z',
    'screen': 'M3.5 4.5h17V16h-17zM12 16v4M8 20h8M12 7.5v5M9.8 10.5l2.2 2.2 2.2-2.2',
    'chat': 'M4 4.5h16V16h-8l-5 4.5V16H4zM8.5 10.3v.1M12 10.3v.1M15.5 10.3v.1',
    'print': 'M7 9V3.5h10V9M7 17H3.5V9h17v8H17M7 14h10v6.5H7z',
    'help': 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM9.5 9.7a2.5 2.5 0 1 1 3.7 2.2c-.9.5-1.2 1-1.2 1.9M12 16.7v.1',
    'medical': 'M9.5 4h5v5.5H20v5h-5.5V20h-5v-5.5H4v-5h5.5z',
    'water': 'M12 3.5c3.5 4.2 6 7.3 6 10.5a6 6 0 0 1-12 0c0-3.2 2.5-6.3 6-10.5z',
    'food': 'M4 11.5h16a8 8 0 0 1-16 0zM9 20.5h6M9.5 4c-1.2 1.3 1.2 2.2 0 4M14.5 4c-1.2 1.3 1.2 2.2 0 4',
    'power': 'M13 3 5 13.5h6L10.5 21 19 10.5h-6z',
    'shelter': 'M3.5 11.5 12 4l8.5 7.5M6 9.5V20h12V9.5M10 20v-5.5h4V20',
    'war': 'M12 3.5 5 6v6c0 4.2 2.8 7 7 8.5 4.2-1.5 7-4.3 7-8.5V6z',
    'communication': 'M12 12v9M12 11.9v.1M8.5 14.5a4.5 4.5 0 1 1 7 0M5.7 17a8.5 8.5 0 1 1 12.6 0',
    'repair': 'M20.5 7.5a5 5 0 0 1-6.7 5.2L7 19.5a2.1 2.1 0 0 1-3-3l6.8-6.8a5 5 0 0 1 5.7-6.2l-3 3 4 4z',
    'self-defence': 'M15 6.5a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM5.5 20.5c0-4.5 2.5-8 6.5-8s6.5 3.5 6.5 8',
    'status': 'M3 12.5h4L10 5l4.5 14 2.5-6.5h4',
    'menu': 'M4 7h16M4 12h16M4 17h16',
    'plus': 'M12 5v14M5 12h14',
    'send': 'M12 19.5v-15M5.5 11 12 4.5l6.5 6.5',
}
PAGES = {'/': 'alert', '/browse/2-survival': 'book', '/search': 'search', '/browse/4-global': 'map', '/archives': 'globe', '/browse/5-software': 'screen', '/ai': 'chat', '/print': 'print', '/status': 'status', '/help': 'help'}


def draw(name):
    """An <svg>, or '' if there is no such drawing. Always beside a text, so it is hidden from screen readers."""
    d = LINES.get(name)
    return f'<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="{d}"/></svg>' if d else ''
