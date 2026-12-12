"""Compatible annual production units; no cross-dimensional conversions."""
GROUPS = (
    {"hours/year":1., "days/year":24., "minutes/year":1/60},
    {"years":12., "months":1.},
    {"tonne":1000., "kg":1., "kt":1000000.},
    {"m3":1000., "litre":1.},
    {"unit":1., "piece":1.},
)
ALIASES = {"l":"litre","kilogram":"kg","metric tonne":"tonne","t":"tonne","tonnes":"tonne","metric tonnes":"tonne","kilograms":"kg","m³":"m3","litres":"litre","liter":"litre","liters":"litre","units":"unit","pieces":"piece"}
def canonical_unit(unit):
    u=unit.strip().casefold()
    return ALIASES.get(u,u)
def compatible_units(unit):
    base=canonical_unit(unit)
    for group in GROUPS:
        if base in group:
            return [unit]+[u for u in group if u!=base]
    return [unit]
def unit_factor(source,target):
    a,b=canonical_unit(source),canonical_unit(target)
    if a==b:return 1.
    for group in GROUPS:
        if a in group and b in group:return group[a]/group[b]
    raise ValueError("Incompatible production units")
