"""Soil helpers. Soil values themselves come from planner.soil_1km (SoilGrids 2.0, 1 km)."""


def texture_class(sand: float, silt: float, clay: float) -> str:
    """USDA soil texture triangle (percentages)."""
    if clay >= 40:
        return "Silty clay" if silt >= 40 else ("Clay" if sand <= 45 else "Sandy clay")
    if clay >= 27:
        if sand <= 20:
            return "Silty clay loam"
        return "Clay loam" if sand <= 45 else "Sandy clay loam"
    if clay >= 20 and sand > 45:
        return "Sandy clay loam"
    if silt >= 80 and clay < 12:
        return "Silt"
    if silt >= 50:
        return "Silt loam"
    if sand >= 85:
        return "Sand"
    if sand >= 70:
        return "Loamy sand"
    if sand >= 52 or (clay < 7 and silt < 50):
        return "Sandy loam"
    return "Loam"
