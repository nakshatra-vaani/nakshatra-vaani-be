# charts sub-package: divisional chart generators (D2-D60, all 19 vargas)
from app.core.charts.divisional_generator import generate_divisional_chart

def generate_d2_from_d1(p, h): return generate_divisional_chart("D2", p, h)
def generate_d3_from_d1(p, h): return generate_divisional_chart("D3", p, h)
def generate_d4_from_d1(p, h): return generate_divisional_chart("D4", p, h)
def generate_d5_from_d1(p, h): return generate_divisional_chart("D5", p, h)
def generate_d6_from_d1(p, h): return generate_divisional_chart("D6", p, h)
def generate_d7_from_d1(p, h): return generate_divisional_chart("D7", p, h)
def generate_d8_from_d1(p, h): return generate_divisional_chart("D8", p, h)
def generate_d9_from_d1(p, h): return generate_divisional_chart("D9", p, h)
def generate_d10_from_d1(p, h): return generate_divisional_chart("D10", p, h)
def generate_d11_from_d1(p, h): return generate_divisional_chart("D11", p, h)
def generate_d12_from_d1(p, h): return generate_divisional_chart("D12", p, h)
def generate_d16_from_d1(p, h): return generate_divisional_chart("D16", p, h)
def generate_d20_from_d1(p, h): return generate_divisional_chart("D20", p, h)
def generate_d24_from_d1(p, h): return generate_divisional_chart("D24", p, h)
def generate_d27_from_d1(p, h): return generate_divisional_chart("D27", p, h)
def generate_d30_from_d1(p, h): return generate_divisional_chart("D30", p, h)
def generate_d40_from_d1(p, h): return generate_divisional_chart("D40", p, h)
def generate_d45_from_d1(p, h): return generate_divisional_chart("D45", p, h)
def generate_d60_from_d1(p, h): return generate_divisional_chart("D60", p, h)

__all__ = [
    "generate_d2_from_d1",
    "generate_d3_from_d1",
    "generate_d4_from_d1",
    "generate_d5_from_d1",
    "generate_d6_from_d1",
    "generate_d7_from_d1",
    "generate_d8_from_d1",
    "generate_d9_from_d1",
    "generate_d10_from_d1",
    "generate_d11_from_d1",
    "generate_d12_from_d1",
    "generate_d16_from_d1",
    "generate_d20_from_d1",
    "generate_d24_from_d1",
    "generate_d27_from_d1",
    "generate_d30_from_d1",
    "generate_d40_from_d1",
    "generate_d45_from_d1",
    "generate_d60_from_d1",
]
