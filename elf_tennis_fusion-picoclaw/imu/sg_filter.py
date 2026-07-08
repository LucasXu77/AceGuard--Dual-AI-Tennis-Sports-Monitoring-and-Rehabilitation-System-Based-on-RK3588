# sg_filter.py — Savitzky-Golay Filter (Pure Python, no scipy required)
import math
from collections import deque
from typing import List

def _sg_coeffs(window_size: int, poly_order: int, deriv: int = 0) -> List[float]:
    if window_size % 2 == 0: window_size += 1
    if window_size <= poly_order:
        raise ValueError(f"window_size ({window_size}) must be > poly_order ({poly_order})")
    half = window_size // 2; m = poly_order + 1
    A = [[(i - half) ** j for j in range(m)] for i in range(window_size)]
    AtA = [[sum(A[k][i] * A[k][j] for k in range(window_size)) for j in range(m)] for i in range(m)]
    b = [0.0] * m; b[deriv] = math.factorial(deriv)
    aug = [AtA[i] + [b[i]] for i in range(m)]
    for col in range(m):
        pivot_row = max(range(col, m), key=lambda r: abs(aug[r][col]))
        if pivot_row != col: aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        pivot = aug[col][col]
        if abs(pivot) < 1e-14: continue
        for row in range(col + 1, m):
            factor = aug[row][col] / pivot
            if abs(factor) < 1e-14: continue
            for j in range(col, m + 1): aug[row][j] -= factor * aug[col][j]
    sol = [0.0] * m
    for i in range(m - 1, -1, -1):
        s = aug[i][m]
        for j in range(i + 1, m): s -= aug[i][j] * sol[j]
        sol[i] = s / aug[i][i] if abs(aug[i][i]) > 1e-14 else 0.0
    coeffs = []
    for k in range(window_size):
        x = k - half; val = sol[0]; x_pow = x
        for j in range(1, m): val += sol[j] * x_pow; x_pow *= x
        coeffs.append(val)
    return coeffs

class SGFilter:
    def __init__(self, window_size: int = 11, poly_order: int = 3):
        if window_size % 2 == 0: window_size += 1
        self.window_size = window_size; self.poly_order = poly_order
        self._half = window_size // 2
        self._coeffs = _sg_coeffs(window_size, poly_order, deriv=0)
        self._buf = deque(maxlen=window_size)
    def update(self, value: float) -> float:
        self._buf.append(value)
        if len(self._buf) < self.window_size: return value
        return sum(c * v for c, v in zip(self._coeffs, self._buf))
    def reset(self): self._buf.clear()
    @property
    def delay_samples(self) -> int: return self._half

class SGMultiChannel:
    def __init__(self, num_channels: int, window_size: int = 11, poly_order: int = 3):
        self.filters = [SGFilter(window_size, poly_order) for _ in range(num_channels)]
    def update(self, values: List[float]) -> List[float]:
        return [f.update(v) for f, v in zip(self.filters, values)]
    def reset(self):
        for f in self.filters: f.reset()
