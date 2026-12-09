from evidence_costs import canonical, normalize, mass_capacity

def test_mass_aliases():
    assert canonical("metric tonnes per year") == "tonne/year"
    assert normalize(1000, "kg/year", "t/year") == 1

def test_annual_capacity():
    assert mass_capacity("Production capacity of 1.5 million tonnes per year") == 1500000
    assert mass_capacity("Production capacity of 25,000 tonnes/y") == 25000

def test_reject_daily_and_storage():
    assert mass_capacity("Production capacity of 100 tonnes per day") is None
    assert mass_capacity("Storage capacity of 100 tonnes per year") is None
