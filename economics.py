import math
import numpy_financial as nf
# All money in OMR; rates are fractions. Constant real annual operations.
def recovery_year(flows, rate=0, terminal=0):
 """Interpolate recurring cash only. Terminal proceeds arrive at year end."""
 total=flows[0]
 if total>=0:return None
 for year,cash in enumerate(flows[1:],1):
  factor=(1+rate)**year
  recurring=(cash-(terminal if year==len(flows)-1 else 0))/factor
  if total+recurring>=0:return year-1-total/recurring
  total+=cash/factor
  if total>=0:return float(year)
 return None

def calculate(a):
 if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 for v in a.values()):
  raise ValueError('Inputs must be finite nonnegative numbers')
 if any(int(a[k]) != a[k] for k in ('years','loan_years','tax_holiday')):
  raise ValueError('Project, loan and tax holiday periods must be whole years')
 q=a['capacity']*a['utilization']; n=int(a['years']); d=a['discount']
 if n>100 or not 0<a['hours']<=8760: raise ValueError('Use at most 100 project years and 1–8760 hours per year')
 life=a.get('depreciation_years',n)
 if int(life)!=life or not 1<=life<=100: raise ValueError('Enter a whole depreciation life between 1 and 100 years')
 if any(a[k]>1 for k in ('utilization','import_share','customs','contingency','vat','vat_recovery','tax','debt_share','interest','discount')): raise ValueError('Rates must be fractions')
 if a['debt_share'] and not 1<=a['loan_years']<=n: raise ValueError('Loan term must fit project lifetime')
 if q<=0 or n<1 or d<0: raise ValueError('Positive output and lifetime required')
 direct=sum(a[k] for k in ('equipment','installation','construction','infrastructure'))+a.get('engineering',0)+a.get('land_capital',0)
 duty=a['equipment']*a['import_share']*a['customs']; contingency=(direct+duty)*a['contingency']; vat=(direct+duty+contingency)*a['vat']*(1-a['vat_recovery']); fixed_cap=direct+duty+contingency+vat; tci=fixed_cap+a['working_capital'];
 if tci<=0: raise ValueError('Positive investment required')
 variable_unit=sum(a[k] for k in ('raw','logistics','other'))+a.get('waste',0)+a['energy']*a['tariff']+a['water']*a['water_price']+a['gas']*a['gas_price']; variable=q*variable_unit; fixed=a['labor']+a['maintenance']+a['land']+a['overhead']; revenue=q*(a['price']+a['byproduct']); dep=(fixed_cap-a.get('land_capital',0))/life; debt=tci*a['debt_share']; term=int(a['loan_years']); payment=float(-nf.pmt(a['interest'],term,debt)) if debt else 0; balance=debt
 project=[-tci]; equity=[-(tci-debt)]; rows=[]; profits=[]
 for y in range(1,n+1):
  dep_year=dep if y<=life else 0.0
  interest=balance*a['interest'] if y<=term else 0; principal=min(balance,max(0,payment-interest)) if y<=term else 0; balance-=principal; ebit=revenue-variable-fixed-dep_year; rate=0 if y<=a['tax_holiday'] else a['tax']; tax=max(0,ebit)*rate; equity_tax=max(0,ebit-interest)*rate; profit=ebit-interest-equity_tax; profits.append(profit); recovery=(a['working_capital']+a.get('terminal_net_salvage',0)) if y==n else 0; p=ebit-tax+dep_year+recovery; e=profit+dep_year-principal+recovery; project.append(p);equity.append(e);rows.append(dict(year=y,revenue=revenue,variable=variable,fixed=fixed,depreciation=dep_year,interest=interest,principal=principal,tax=equity_tax,project_tax=tax,gross_operating_surplus=revenue-variable-fixed,operating_profit=ebit,working_capital_recovery=a['working_capital'] if y==n else 0,net_salvage=a.get('terminal_net_salvage',0) if y==n else 0,net_profit=profit,project_cash=p,equity_cash=e,cumulative=sum(project)))
 def payback(flows,rate):
  return recovery_year(flows,rate,recovery)
 def npv_price(price):
  operating=q*(price+a['byproduct'])-variable-fixed
  return float(nf.npv(d,[-tci]+[operating-max(0,operating-rows[y-1]['depreciation'])*(0 if y<=a['tax_holiday'] else a['tax'])+((a['working_capital']+a.get('terminal_net_salvage',0)) if y==n else 0) for y in range(1,n+1)]))
 lo=0;hi=max(1,a['price'],(variable+fixed+tci)/q)
 for _ in range(100):
  if npv_price(hi)>=0:break
  hi*=2
 else:raise ValueError('No finite break-even price found. Check tax rate and depreciation.')
 for _ in range(70):
  mid=(lo+hi)/2
  if npv_price(mid)<0:lo=mid
  else:hi=mid
 msp=0.0 if npv_price(0)>=0 else (lo+hi)/2
 irr=float(nf.irr(project)); margin=a['price']+a['byproduct']-variable_unit
 discounted_output=sum(q/(1+d)**y for y in range(1,n+1))
 lcop=(tci+sum((variable+fixed)/(1+d)**y for y in range(1,n+1))-(a['working_capital']+a.get('terminal_net_salvage',0))/(1+d)**n)/discounted_output
 return {'LCOP (OMR/unit)':lcop,'TCI (OMR)':tci,'Annual fixed OPEX (OMR)':fixed,'Annual variable OPEX (OMR)':variable,'Annual revenue (OMR)':revenue,'Annual by-product revenue (OMR)':q*a['byproduct'],'Initial debt (OMR)':debt,'Initial equity (OMR)':tci-debt,'Annual tax, year 1 (OMR)':rows[0]['tax'],'Annual net profit, year 1 (OMR)':profits[0],'Unit production cost (OMR/unit)':(variable+fixed+dep)/q,'MSP, NPV=0 (OMR/unit)':msp,'NPV, project (OMR)':float(nf.npv(d,project)),'IRR, project (%)':irr*100 if math.isfinite(irr) else None,'ROI, year 1 project (%)':100*(revenue-variable-fixed-dep-max(0,revenue-variable-fixed-dep)*(0 if a['tax_holiday'] else a['tax']))/tci,'Simple payback (years)':payback(project,0),'Discounted payback (years)':payback(project,d),'Break-even output (units/year)':(fixed+dep)/margin if margin>0 else None,'Equity NPV (OMR)':float(nf.npv(d,equity)),'Annual output':q},rows


def cashflow_timeline(metrics, rows):
    """Present the existing year-zero convention without shifting operating rows."""
    investment = metrics['TCI (OMR)']
    equity = metrics['Initial equity (OMR)']
    timeline = [dict.fromkeys(rows[0], 0)]
    timeline[0].update(year=0, phase='Construction', project_cash=-investment,
                       equity_cash=-equity, cumulative=-investment,
                       cumulative_equity=-equity, initial_investment=investment,
                       debt_draw=metrics['Initial debt (OMR)'])
    running = -equity
    for index, row in enumerate(rows):
        running += row['equity_cash']
        timeline.append({**row, 'phase':'Operation and terminal' if index==len(rows)-1 else 'Operation',
                         'cumulative_equity':running,'initial_investment':0,'debt_draw':0})
    return timeline


def published_validation(initial=25000, savings=8000, salvage=5000, years=5, marr=.20, references=(934.29,21.58,2324.80)):
    """Sullivan et al., Engineering Economy 16e, examples 5-1 and 5-13; USD throughout."""
    a=dict.fromkeys(('equipment installation construction infrastructure working_capital contingency import_share raw logistics other energy tariff water water_price gas gas_price labor maintenance land overhead price byproduct customs vat vat_recovery tax tax_holiday debt_share interest loan_years discount capacity utilization hours years').split(),0)
    a.update(equipment=initial,price=savings,capacity=1,utilization=1,hours=1,years=years,discount=marr,terminal_net_salvage=salvage)
    m,rows=calculate(a)
    results=[]
    for label,actual,reference in [('Present worth (USD)',m['NPV, project (OMR)'],references[0]),('IRR (%)',m['IRR, project (%)'],references[1]),('Future worth (USD)',m['NPV, project (OMR)']*(1+marr)**years,references[2])]:
        results.append({'Indicator':label,'Published':reference,'Calculated':actual,'Deviation (%)':100*(actual-reference)/abs(reference) if actual is not None and reference else None,'Pass':actual is not None and abs(actual-reference)<=.02})
    return results
