"""San Francisco International Airport. Heights are above the sea; fitted to the 2023 lidar, colours by eye."""
import numpy as np
from landmarks import circle, landmark, rect
from models.venues import terrain
WHITE, STEEL, GLASS = (226, 228, 226), (188, 194, 198), (96, 122, 136)
@landmark("sfo_control_tower", (-21280.4, 8637.8), 0.)
def sfo_control_tower(m):
    fins = lambda u, y: np.where((u % 3.2 < 1.1)[:, None], WHITE, STEEL)
    m.prism(circle(12.4, 64), 3, 18.5, lambda u, y: np.where(((y % 4.2 < 1.3) | (u % 5 < .8))[:, None], WHITE, GLASS), roof=STEEL, windows=True)
    m.prism(circle(6.4, 48), 18, 40, fins, top=circle(7.4, 48)); m.prism(circle(7.4, 48), 40, 58, fins, top=circle(11.8, 64)[::1][np.linspace(0, 63, 48).astype(int)]); m.prism(circle(12, 64), 58, 62.4, WHITE, roof=STEEL)
    m.prism(circle(7.6, 48, 3.4, 1.8), 62, 69.4, lambda u, y: np.where(((u % 3 < .5) | (y < 1) | (y > 6.4))[:, None], WHITE, (58, 78, 92)), top=circle(8.6, 48, 3.4, 1.8), windows=True, roof=WHITE); m.prism(circle(8.8, 48, 3.4, 1.8), 69.2, 70.4, WHITE); m.prism(circle(4.6, 32, 5.4, 3), 70, 72, STEEL); m.line([(7.9, 72, -.6), (7.9, 80, -.6)], .4, STEEL)
@landmark("sfo_international_terminal", (-21780.4, 8678.9), 72.1)
def sfo_international_terminal(m):
    A = [-121, -110, -100, -90, -80, -65, -50, -40, -30, -20, -10, 0, 10, 20, 30, 40, 50, 65, 80, 90, 100, 110, 121]; Y = [37, 38.5, 39.9, 41, 42, 42.5, 41.9, 40.5, 38.5, 39.9, 41.8, 42.4, 41.7, 39.8, 38.6, 40.7, 41.9, 42.5, 41.9, 40.9, 39.8, 38.4, 37]
    def roof(q, y=None): a, b = q[:, 0], q[:, 1]; sky = (abs(a) < 28) & (abs((b + 60) % 19 - 9.5) < 2.2); return np.where(sky[:, None], (150, 176, 190), np.where((abs((a + 200) % 12 - 6) < .6)[:, None], STEEL, WHITE))
    def wall(q, y): return np.where(((y % 5 < .9) | (q[:, 0] % 6 < .7))[:, None], WHITE, GLASS)
    m.prism(rect(-105, 105, -47, -29), 2.6, 33.3, lambda u, y: np.where(((y % 5 < 1.4) | (u % 6 < .8))[:, None], WHITE, GLASS), roof=STEEL, windows=True); terrain(m, rect(-121, 121, -30, 37), lambda q: np.interp(q[:, 0], A, Y), 2.6, roof, wall)
