"""Sensitivity screening using the approved project cash-flow model."""
from economics import calculate

NPV = 'NPV, project (OMR)'
CAPITAL = ('equipment','installation','construction','infrastructure','engineering','land_capital','working_capital')
OPEX = ('raw','logistics','other','waste','labor','maintenance','land','overhead','tariff','water_price','gas_price')
DRIVERS = {
    'Selling price': ('price',),
    'Total capital scope': CAPITAL,
    'Cash OPEX': OPEX,
    'Feedstock price': ('raw',),
    'Utility prices': ('tariff','water_price','gas_price'),
    'Production capacity': ('capacity',),
    'Utilization': ('utilization',),
    'Discount rate': ('discount',),
}


def varied(base, keys, percentage):
    result = dict(base)
    for key in keys:
        if key in result:
            value = result[key]*(1+percentage/100)
            result[key] = min(value, 1.) if key in ('utilization','discount') else value
    return result


def assess_sensitivity(base, ranges, combined):
    baseline = calculate(base)[0]
    scenarios = [{'Scenario':'Realistic baseline', **baseline}]
    # Cash OPEX includes feedstock and utilities. Combined values therefore use
    # one OPEX multiplier and never stack component shocks onto it.
    for name, changes in combined.items():
        case = dict(base)
        for label, pct in changes.items():
            case = varied(case, DRIVERS[label], pct)
        scenarios.append({'Scenario':name, **calculate(case)[0]})
    tornado, curves = [], []
    for label, keys in DRIVERS.items():
        low, high = ranges[label]
        points = sorted(set([low, low/2, 0., high/2, high]))
        changes = {}
        for shock in points:
            case = varied(base,keys,shock)
            value = calculate(case)[0][NPV]
            changes[shock] = value-baseline[NPV]
            curves.append({'Driver':label,'Input change (%)':shock,'Project NPV (OMR)':value,
                           'Effective input':case[keys[0]] if len(keys)==1 else None})
        tornado.append({'Driver':label,'Low input':changes[low],'High input':changes[high]})
    tornado.sort(key=lambda row: max(abs(row['Low input']),abs(row['High input'])),reverse=True)
    return scenarios,tornado,curves


def economic_thresholds(base):
    """Single-variable, zero-project-NPV thresholds for the approved cash flow."""
    baseline = calculate(base)[0]
    def root(value_at, low, high, increasing):
        if (value_at(low)>0)==(value_at(high)>0):
            return None
        for _ in range(38):
            mid=(low+high)/2
            if (value_at(mid)>0)==increasing:
                high=mid
            else:
                low=mid
        return (low+high)/2

    def capital_case(factor):
        return calculate(varied(base,CAPITAL,(factor-1)*100))[0]
    def utilization_npv(value):
        return calculate({**base,'utilization':value})[0][NPV]
    def opex_npv(factor):
        return calculate(varied(base,OPEX,(factor-1)*100))[0][NPV]
    capital_factor=root(lambda x:capital_case(x)[NPV],1e-6,16.,False)
    opex_factor=root(opex_npv,0.,16.,False)
    return {
        'Minimum selling price': baseline['MSP, NPV=0 (OMR/unit)'],
        'Maximum total investment': capital_case(capital_factor)['TCI (OMR)'] if capital_factor is not None else None,
        'Minimum utilization (%)': (lambda x:x*100 if x is not None else None)(root(utilization_npv,.000001,1.,True)),
        'Maximum annual OPEX': (baseline['Annual fixed OPEX (OMR)']+baseline['Annual variable OPEX (OMR)'])*opex_factor if opex_factor is not None else None,
        'NPV at full utilization': utilization_npv(1.),
    }


def risk_register(profile, site, metrics, basis, location):
    downside=metrics[NPV]<0
    price=basis.get('price',{})
    water=location.get('Water',{}).get('status','pending')
    technical={'brick':('Clay variability and kiln performance','Qualify clay blends and run firing trials before locking yield and thermal demand.'),
               'ammonia':('Electrolyzer-to-synthesis availability','Validate joint uptime, buffering and loop turndown against the power profile.'),
               'hydrogen':('Stack lifetime and compression','Validate degradation, replacement allowances, pressure scope and availability.')}.get(profile,
               ('Unverified plant performance','Obtain performance and availability guarantees for the selected process.'))
    environment={'brick':('Kiln emissions and handling dust','Measure flue emissions and verify capture and permitting scope.'),
                 'ammonia':('Water demand and emissions inventory','Confirm intake and discharge permits and verify electricity emissions accounting.'),
                 'hydrogen':('Water demand and electricity emissions','Confirm intake and discharge conditions and verify the electricity sourcing basis.')}.get(profile,
                 ('Environmental permit and resource use','Confirm the site-specific environmental scope and mitigation budget.'))
    records=[
        ('Economic','Negative project NPV' if downside else 'Capital and operating cost uncertainty',
         'Reprice scope and use the zero-NPV thresholds to set negotiation targets.',3 if downside else 2,3,'Approved project NPV'),
        ('Market','Selling-price realization','Seek buyer indications on volume, term, quality and delivery basis.',3 if price.get('status','').startswith('Hypothetical') else 2,3,price.get('basis','Review the approved price basis.')),
        ('Technical',*technical,2,3,'Conceptual risk based on the selected process.'),
        ('Environmental',*environment,2,2,'Screening judgment. Confirm facility-specific impacts and permit conditions.'),
        ('Location',f'Utility allocation at {site}','Obtain binding connection and volume offers and check excluded offsite works.',3 if water=='pending' else 2,3,f'Location water evidence status: {water}.'),
    ]
    return sorted([{'Category':c,'Risk':r,'Mitigation':m,'Likelihood':l,'Impact':i,'Score':l*i,'Basis':b}
                   for c,r,m,l,i,b in records],key=lambda x:-x['Score'])
