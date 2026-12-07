"""Auditable investment subtotals. Missing inputs remain unknown."""
import math

from engineering_assessment import IEA, omr_range, profile_for

CBO = "https://cbo.gov.om/Pages/FixedPeg.aspx"

def comparable_hs_codes(product):
    return {'ammonia': ['281410'], 'hydrogen': ['280410'], 'brick': ['690410']}.get(profile_for(product), [])


CAPITAL = {
    'equipment':'Equipment', 'installation':'Installation', 'construction':'Construction',
    'engineering':'Engineering', 'infrastructure':'Infrastructure',
    'land_capital':'Land purchase / development', 'working_capital':'Working capital',
}
FIXED = {'labor':'Labor', 'maintenance':'Maintenance', 'land':'Annual land rent', 'overhead':'Overhead'}
VARIABLE = {'raw':'Raw materials', 'logistics':'Logistics', 'waste':'Waste treatment', 'other':'Other variable costs'}


def cost_breakdown(proposed):
    """Reproduce the financial cost basis while allowing partially populated inputs."""
    def value(key):
        amount = proposed.get(key, {}).get('value')
        return amount if type(amount) in (float, int) and math.isfinite(amount) and amount >= 0 else None

    def computed(keys, equation):
        numbers = [value(k) for k in keys]
        return equation(*numbers) if all(n is not None for n in numbers) else None

    capital = {label:value(key) for key,label in CAPITAL.items()}
    duty = computed(('equipment','import_share','customs'), lambda a,b,c:a*b*c)
    direct_values = [value(k) for k in CAPITAL if k!='working_capital']
    direct = sum(direct_values) if all(n is not None for n in direct_values) else None
    contingency = (direct+duty)*value('contingency') if None not in (direct,duty,value('contingency')) else None
    vat = ((direct+duty+contingency)*value('vat')*(1-value('vat_recovery'))
           if None not in (direct,duty,contingency,value('vat'),value('vat_recovery')) else None)
    capital.update({'Customs duty':duty, 'Contingency':contingency, 'Nonrecoverable VAT':vat})

    annual = computed(('capacity','utilization'), lambda a,b:a*b)
    operating = {label:value(key) for key,label in FIXED.items()}
    operating.update({label:value(key)*annual if None not in (annual,value(key)) else None
                      for key,label in VARIABLE.items()})
    for label, quantity, price in [('Electricity','energy','tariff'),('Water','water','water_price'),
                                   ('Fuel gas','gas','gas_price')]:
        operating[label] = computed(('capacity','utilization',quantity,price), lambda a,b,c,d:a*b*c*d)

    def summarize(lines):
        disclosed = [amount for amount in lines.values() if amount is not None]
        missing = [label for label,amount in lines.items() if amount is None]
        return {'lines':lines, 'pending':missing, 'subtotal':sum(disclosed) if disclosed else None,
                'total':sum(disclosed) if not missing else None}

    return summarize(capital), summarize(operating)


def installed_benchmarks(product, route, capacity, unit):
    """Keep installed-package markers separate from the disaggregated financial costs."""
    profile = profile_for(product)
    if profile not in ('ammonia','hydrogen'):
        return []
    technologies = route.get('stage_technologies',{})
    if technologies.get('Electrolysis') not in ('PEM electrolysis','Alkaline electrolysis'):
        return []
    power = next((q['value'] for q in route.get('quantities',[])
                  if q.get('quantity')=='Electrolysis electrical design load' and q.get('unit')=='MW'),None)
    if not power:
        return []
    packages = [('Electrolysis installed package',power*1000,'kW electrical',
                 (1920,2500),IEA+'#page=6')]
    factor = {'tonne':1,'tonnes':1,'t':1,'kg':.001}.get(unit.strip().casefold())
    if profile=='ammonia' and factor and technologies.get('Nitrogen separation')=='Cryogenic air separation':
        packages.append(('Haber–Bosch with air separation',capacity*factor,'tonnes/year',
                         (560,980),IEA+'#page=7'))
    rows = []
    for label, scale, basis, usd_range, url in packages:
        low, high = omr_range(tuple(rate*scale for rate in usd_range))
        rows.append({'Package':label,'Scaled to':f'{scale:,.2f} {basis}',
                     'Installed CAPEX low (OMR)':low,'Installed CAPEX high (OMR)':high,
                     'Fixed OPEX low (OMR/year)':low*.03,'Fixed OPEX high (OMR/year)':high*.03,
                     'source':url,'currency_source':CBO,
                     'basis':'2025 IEA international installed cost × approved design capacity ÷ 2.6008 USD/OMR; fixed OPEX at 3% of installed package cost. No Oman multiplier or escalation applied without a comparable index.'})
    return rows
