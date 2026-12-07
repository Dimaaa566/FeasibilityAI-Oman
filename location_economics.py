from economics import calculate
import math

def compare_locations(base, sites, current, unit):
    baseline=calculate(base)[0]['NPV, project (OMR)']
    required={'land','infrastructure','logistics','tax','tax_holiday','customs'}
    for consumption,price in [('energy','tariff'),('water','water_price'),('gas','gas_price')]:
        if base.get(consumption,0)>0:required.add(price)
    expected={'land':'OMR/year','infrastructure':'OMR','logistics':'OMR/'+unit,'tax':'fraction','tax_holiday':'years','customs':'fraction','tariff':'OMR/kWh','water_price':'OMR/m³','gas_price':'OMR/m³'}
    results=[]
    for site in sites:
        if site['name']==current:continue
        trial=dict(base);used=[]
        for key in sorted(required):
            row=site.get('economic_parameters',{}).get(key,{})
            v=row.get('value')
            if row.get('links') and row.get('unit')==expected[key] and isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>=0:
                trial[key]=v;used.append(key)
        missing=sorted(required-set(used))
        npv=calculate(trial)[0]['NPV, project (OMR)'] if used else None
        results.append({'Location':site['name'],'Screening NPV (OMR)':npv,'NPV change (OMR)':npv-baseline if npv is not None else None,'Updated inputs':', '.join(used),'Missing inputs':', '.join(missing),'Status':'Partial comparison — not a relocation verdict' if missing else 'Cost screening — engineering reapproval required'})
    return results
