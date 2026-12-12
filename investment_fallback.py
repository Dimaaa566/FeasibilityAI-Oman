"""Quota-independent screening inputs. All scenario rates are editable assumptions."""
import math
import re

from engineering_assessment import profile_for
from screening import dependent_screening, screening_range


def fallback_costs(product, unit, route, location, basis, references, validate):
    capacity = basis['capacity']['value']
    hours = basis.get('hours', {}).get('value') or 8000
    output_rate = capacity / hours
    normalized_unit = unit.strip().casefold()
    tonnes = {'t': 1, 'tonne': 1, 'tonnes': 1, 'kg': .001}.get(normalized_unit)
    profile = profile_for(product)
    if tonnes is None and profile == 'brick' and normalized_unit in {'unit', 'units', 'piece', 'pieces', 'brick', 'bricks'}:
        tonnes = .003
    if tonnes is None:
        # A kg-equivalent scenario keeps item and volume projects dimensionally explicit.
        tonnes = .001 if normalized_unit in {'l', 'litre', 'liter', 'piece', 'pieces', 'unit', 'units'} else 1
        mass_note = f'Assumed {tonnes * 1000:g} kg per {unit}; replace with the product mass or bulk density. '
    else:
        mass_note = f'Basis: {tonnes * 1000:g} kg per {unit}. '

    identity = product.casefold()
    # Proxy plant: bare package cost at reference t/y, delivery feed cost,
    # electricity, process water, and natural gas per tonne of product.
    if profile == 'ammonia':
        nominal, cost, feed, power, water, gas = 100000, 32e6, 0, 11000, 2.2, 0
        proxy = 'renewable ammonia synthesis with alkaline electrolysis and onsite nitrogen'
    elif profile == 'hydrogen':
        nominal, cost, feed, power, water, gas = 10000, 24e6, 0, 55000, 15, 0
        proxy = 'renewable hydrogen electrolysis'
    elif profile == 'brick':
        nominal, cost, feed, power, water, gas = 100000, 1.9e6, 9, 95, .18, 83
        proxy = 'clay extrusion, drying and kiln firing'
    elif 'Grinding' in route.get('process_blocks',[]) and 'Classification' in route['process_blocks']:
        nominal, cost, feed, power, water, gas = 100000, 2.5e6, 8, 75, .05, 0
        proxy = 'dry mineral milling and classification'
    elif re.search(r'alumini?um', identity):
        nominal, cost, feed, power, water, gas = 20000, 7e6, 1000, 650, .55, 35
        proxy = 'metal extrusion and thermal finishing'
    elif re.search(r'cardboard|corrugat|carton', identity):
        nominal, cost, feed, power, water, gas = 30000, 4e6, 260, 160, .3, 18
        proxy = 'paperboard converting with steam corrugation'
    elif re.search(r'plastic|polymer|polyethylene|pvc', identity):
        nominal, cost, feed, power, water, gas = 15000, 3e6, 390, 650, .4, 0
        proxy = 'electrically heated polymer conversion'
    else:
        nominal, cost, feed, power, water, gas = 20000, 4e6, 100, 400, .8, 30
        proxy = 'generic mixed-utility manufacturing proxy requiring route-specific replacement'

    out = {}
    def get(key):
        return (basis.get(key) or out.get(key) or {}).get('value')
    def put(key, value, reason, links=(), inactive=False):
        if key in basis or key in out or validate({'value': value}, key) is None:
            return
        out[key] = {
            'value': value, 'basis': reason, 'links': list(links),
            'status': ('Hypothetical screening assumption — explicitly not applicable'
                       if inactive else 'Engineering estimate — screening assumption'),
            **screening_range(key, value),
        }

    put('hours', hours, '8,000 scheduled hours/year provisional continuous operating basis.')
    put('years', 20, '20-year provisional screening horizon before major capital renewal.')
    put('utilization', .85, '85% nameplate utilization screening scenario.')
    ratio = capacity * tonnes / nominal
    trains = max(1, math.ceil(ratio / 2))
    put('equipment', trains * cost * (ratio / trains)**.65,
        f'{mass_note}{proxy}: assumed OMR {cost:,.0f} bare equipment at {nominal:,} t/y × '
        f'{trains} train(s) × ({ratio / trains:.4g})^0.65. Excludes installation and offsites. '
        'Small-scale extrapolation and identical trains require vendor confirmation.')
    if feed:
        put('raw', feed * tonnes, f'{mass_note}Assumed delivered primary feed allowance of OMR {feed:g}/t of product for {proxy}.')
    else:
        put('raw', 0., 'Water is charged under utilities. No separate feedstock purchase assumed in the electrolysis proxy.', inactive=True)

    schedule = route.get('equipment_schedule') or []
    loads = [(row.get('count'), row.get('power')) for row in schedule]
    scheduled_power = (sum(kw for count, kw in loads)
                       if loads and all(type(count) in (float, int) and type(kw) in (float, int)
                                        and math.isfinite(count) and math.isfinite(kw)
                                        and count > 0 and kw >= 0 for count, kw in loads) else 0)
    if scheduled_power and route.get('assumptions',{}).get('complete_power'):
        put('energy', scheduled_power / output_rate,
            f'{scheduled_power:,.2f} kW summed from the approved equipment schedule ÷ {output_rate:,.4g} {unit}/h. Assumes concurrent operation.')
    put('energy', power * tonnes, f'{mass_note}Assumed {power:g} kWh/t for {proxy}.')
    put('water', water * tonnes, f'{mass_note}Assumed {water:g} m³/t net process and service water for {proxy}.')
    put('gas', gas * tonnes, f'{mass_note}Assumed {gas:g} standard m³/t for {proxy}.', inactive=gas == 0)
    tariff = next((ref for ref in references if ref.get('electricity_flat_tariff')), {})
    flat = tariff.get('electricity_flat_tariff', {})
    voltage = '132–400 kV' if power * tonnes * output_rate >= 20000 else '11 kV'
    put('tariff', flat.get(voltage, .025), f'{voltage} supply scenario. Confirm site, tariff category and effective contract rate.',
        [tariff['url']] if voltage in flat else [])
    put('water_price', 1.32, 'OMR 1.32/m³ non-residential water proxy; verify the site and service conditions.')
    put('gas_price', .06 if get('gas') else 0.,
        'OMR 0.06/standard m³ industrial fuel scenario; confirm contract and calorific basis.' if get('gas')
        else 'No natural gas consumption in the current route basis.', inactive=get('gas') == 0)

    fte = max(4, math.ceil(16 * ratio**.55 * hours / 8000))
    put('labor', fte * 8400, f'{fte} production FTE scaled from 16 at the reference capacity and 8,000 h/year × OMR 8,400 loaded per FTE/year.')
    land_rate = location.get('economic_parameters', {}).get('land_rate', {})
    rent = land_rate.get('value') or 1.
    area = max(500, 5000 * ratio**.65)
    put('land', area * rent, f'{area:,.0f} m² conceptual site × OMR {rent:g}/m²/year leased-land proxy.', land_rate.get('links') or [])
    put('land_capital', 0., 'Serviced plot leased; rent is included in fixed OPEX and site connections in infrastructure.', inactive=True)
    put('logistics', 3.5 * tonnes, f'{mass_note}Assumed outbound local dispatch, 70 km × OMR 0.05/t/km. Excludes export freight.')
    put('waste', 1.25 * tonnes, f'{mass_note}Assumed 0.05 t waste/t product × OMR 25/t handling and disposal.')
    put('other', max(1.5 * tonnes, .02 * (get('raw') + get('logistics'))),
        f'{mass_note}Minor consumables at 2% of feed and dispatch, minimum OMR 1.50/t. Excludes utility, waste and maintenance costs.')

    lending = next((ref for ref in references if ref.get('lending_benchmark')), {})
    for key, value, reason in [
        ('contingency', .15, '15% conceptual contingency before VAT.'),
        ('import_share', .65, '65% of bare equipment assumed imported.'),
        ('customs', .05, '5% duty scenario subject to classification, origin and eligibility.'),
        ('vat_recovery', 1., 'Full input VAT recovery assumed for registered taxable supplies.'),
        ('debt_share', .60, '60% debt share financing scenario.'),
        ('loan_years', min(10, get('years') or 10), 'Indicative ten-year loan capped at project life.'),
        ('discount', .09, '9% real discount rate screening scenario.'),
        ('tax_holiday', 0., 'No unconfirmed tax holiday applied.'),
        ('byproduct', 0., 'No by-product revenue assumed without a sales basis.'),
    ]:
        put(key, value, reason)
    put('interest', lending.get('lending_benchmark', {}).get('rate', .06),
        lending.get('condition', '6% annual borrowing-rate screening scenario.'), [lending['url']] if lending else [])

    out.update(dependent_screening({**basis, **out}, capacity, validate))
    return out
