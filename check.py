import sys,json,math
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from economics import calculate
cases=json.loads((root/'data/cases.json').read_text());out={}
for name,a in cases.items():
 m,rows=calculate(a);q=a['capacity']*a['utilization'];assert math.isclose(m['Annual revenue (OMR)'],q*(a['price']+a['byproduct']))
 # Independent discounted cash flow summation, using explicit capital and operating terms.
 direct=a['equipment']+a['installation']+a['construction']+a['infrastructure']; duty=a['equipment']*a['import_share']*a['customs']; cap=(direct+duty)*(1+a['contingency'])*(1+a['vat']*(1-a['vat_recovery']));tci=cap+a['working_capital']; cost=q*(a['raw']+a['logistics']+a['other']+a['energy']*a['tariff']+a['water']*a['water_price']+a['gas']*a['gas_price'])+a['labor']+a['maintenance']+a['land']+a['overhead'];ebit=q*(a['price']+a['byproduct'])-cost-cap/a['years']; expected=-tci+sum((ebit-max(0,ebit)*(0 if y<=a['tax_holiday'] else a['tax'])+cap/a['years']+(a['working_capital'] if y==a['years'] else 0))/(1+a['discount'])**y for y in range(1,a['years']+1));assert math.isclose(expected,m['NPV, project (OMR)'],abs_tol=1e-5);assert math.isclose(tci,m['TCI (OMR)']);b=dict(a,price=m['MSP, NPV=0 (OMR/unit)']);assert abs(calculate(b)[0]['NPV, project (OMR)'])<.001
 out[name]={'metrics':m,'independent_npv':expected,'difference':m['NPV, project (OMR)']-expected,'checks':'Revenue, TCI, project NPV, MSP root passed','basis':'Illustrative inputs, not validated industrial data'}
(root/'validation/results.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
