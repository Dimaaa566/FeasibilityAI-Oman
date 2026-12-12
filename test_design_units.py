import pytest
from design_units import compatible_units, unit_factor

def test_mass_conversion():
    assert unit_factor("tonne","kg")==1000
    assert unit_factor("kg","kt")==.000001
    assert unit_factor("kt","tonne")==1000

def test_volume_conversion():
    assert unit_factor("m³","litres")==1000
    assert unit_factor("litres","m3")==.001

def test_incompatible_conversion():
    assert "litre" not in compatible_units("tonne")
    with pytest.raises(ValueError):
        unit_factor("kg","litre")
