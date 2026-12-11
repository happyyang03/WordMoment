"""Virtual desktop coordinates and card bounds in Tk's screen coordinate space."""
import sys


def desktop_bounds(root):
    if sys.platform == 'win32':
        import ctypes
        metrics = ctypes.windll.user32.GetSystemMetrics
        x, y, width, height = (metrics(index) for index in (76, 77, 78, 79))
        if width > 0 and height > 0:
            return x, y, width, height
    return (root.winfo_vrootx(), root.winfo_vrooty(),
            root.winfo_vrootwidth(), root.winfo_vrootheight())


def fit_card(config, bounds):
    left, top, width, height = bounds
    config['width'] = max(1, min(config['width'], width))
    config['height'] = max(1, min(config['height'], height))
    config['x'] = max(left, min(config['x'], left + width - config['width']))
    config['y'] = max(top, min(config['y'], top + height - config['height']))
