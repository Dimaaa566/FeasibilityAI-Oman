"""Local financial views. Scenario controls never write to the approved inputs."""
from hashlib import sha256
import altair as alt
import pandas as pd
import streamlit as st
from economics import calculate, cashflow_timeline, recovery_year
from sensitivity import DRIVERS, varied, NPV

TEAL, RED, BLUE = '#08796b', '#c24536', '#466492'
LABELS = ['Selling price','CAPEX','OPEX','Feedstock price','Utility prices',
          'Production capacity','Plant utilization','Discount rate']
METRICS = {
    'Project NPV':'NPV, project (OMR)', 'IRR (%)':'IRR, project (%)',
    'Year 1 ROI (%)':'ROI, year 1 project (%)', 'Payback (yr)':'Simple payback (years)',
    'Discounted (yr)':'Discounted payback (years)', 'Net profit Y1':'Annual net profit, year 1 (OMR)',
    'Revenue / yr':'Annual revenue (OMR)', 'LCOP / unit':'LCOP (OMR/unit)',
    'MSP / unit':'MSP, NPV=0 (OMR/unit)', 'Capital':'TCI (OMR)', 'OPEX / yr':'OPEX',
    'Output / yr':'Annual output'
}

def adjust(base, values):
    case = dict(base)
    for driver, value in zip(DRIVERS, values, strict=True):
        key = DRIVERS[driver][0]
        if key in ('discount','utilization'):
            case[key] = value/100 if value != base[key]*100 else base[key]
        else:
            case = varied(case, DRIVERS[driver], value)
    return case

def flows(series, key):
    kind = st.radio('Cash flow basis', ['Project','Equity'], horizontal=True,key=key+'_basis')
    col = 'project_cash' if kind=='Project' else 'equity_cash'
    acc = 'cumulative' if kind=='Project' else 'cumulative_equity'
    data, points, notes = [], [], []
    for name, df in series.items():
        terminal = df.iloc[-1]['working_capital_recovery']+df.iloc[-1]['net_salvage']
        year = recovery_year(df[col].tolist(),terminal=terminal)
        if year is not None:
            points.append(dict(Year=year, Balance=0, Case=name))
        notes.append(name+' · '+(f'{year:.2f} years' if year is not None else
                     'No initial outlay' if df.iloc[0][col]==0 else 'Not recovered'))
        data.append(pd.DataFrame(dict(Year=df.year, Cash=df[col], Balance=df[acc], Case=name)))
    frame = pd.concat(data,ignore_index=True)
    years = int(frame.Year.max())
    zero = alt.Chart(pd.DataFrame({'zero':[0]})).mark_rule(color='#8293a3').encode(y='zero:Q')
    axis = alt.Axis(format='~s',tickCount=5)
    st.subheader('Annual cash flow · OMR')
    bars = alt.Chart(frame).mark_bar().encode(
        x=alt.X('Year:O',title='Year',axis=alt.Axis(labelAngle=0,labelOverlap='greedy')),
        y=alt.Y('Cash:Q',title=None,axis=axis),xOffset='Case:N',
        color=alt.condition(alt.datum.Cash<0,alt.value(RED),alt.value(TEAL)),
        opacity=alt.condition(alt.datum.Case=='Baseline',alt.value(.45),alt.value(1)),
        tooltip=['Case:N','Year:O',alt.Tooltip('Cash:Q',format=',.2f',title='OMR')])
    st.altair_chart((bars+zero).properties(height=225),use_container_width=True)
    st.caption('Teal = inflow · Red = outflow'+(' · Light bars = baseline' if len(data)>1 else ''))
    st.subheader('Cumulative cash flow · OMR')
    x=alt.X('Year:Q',scale=alt.Scale(domain=[0,years]),axis=alt.Axis(tickMinStep=1,tickCount=6))
    color=alt.Color('Case:N',scale=alt.Scale(domain=list(series),range=[BLUE,TEAL][:len(data)]),
                    legend=alt.Legend(orient='bottom',title=None))
    line=alt.Chart(frame).mark_line(point=True).encode(x=x,y=alt.Y('Balance:Q',title=None,axis=axis),
        color=color,tooltip=['Case:N','Year:Q',alt.Tooltip('Balance:Q',format=',.2f',title='OMR')])
    chart=line+zero
    if points:
        chart+=alt.Chart(pd.DataFrame(points)).mark_circle(size=115,stroke='white').encode(
            x=x,y=alt.Y('Balance:Q',title=None),color=color,
            tooltip=['Case:N',alt.Tooltip('Year:Q',format='.2f',title='Payback')])
    st.altair_chart(chart.properties(height=225),use_container_width=True)
    st.write('**Simple payback**  ·  '+'  |  '.join(notes))

def tornado(rows,ranges):
    data=[]
    for row in rows:
        for i,side in enumerate(['Low input','High input']):
            name=row['Driver']
            data.append(dict(Driver=name,End=side,Change=ranges[name][i],Impact=row[side]))
    chart=alt.Chart(pd.DataFrame(data)).mark_bar(cornerRadius=2).encode(
        x=alt.X('Impact:Q',title='Change in project NPV (OMR)',axis=alt.Axis(format='~s',tickCount=4)),
        y=alt.Y('Driver:N',title=None,sort=[r['Driver'] for r in rows],axis=alt.Axis(labelLimit=115)),
        yOffset='End:N',color=alt.Color('End:N',scale=alt.Scale(domain=['Low input','High input'],
        range=[BLUE,'#d47918']),legend=alt.Legend(title=None,orient='bottom')),
        tooltip=['Driver:N','End:N',alt.Tooltip('Change:Q',title='Input Δ (%)'),
                 alt.Tooltip('Impact:Q',title='Δ NPV (OMR)',format=',.0f')])
    st.altair_chart(chart.properties(height=330),use_container_width=True)

def copy_value(source,target):
    st.session_state[target]=st.session_state[source]

def restore(prefix,values):
    for i,value in enumerate(values):
        for tag in ('s','n'):
            st.session_state[prefix+tag+str(i)]=value

@st.fragment
def dashboard(base,project,unit):
    prefix='sim_'+sha256(repr((project,unit,sorted(base.items()))).encode()).hexdigest()[:16]
    defaults=[0.]*6+[base['utilization']*100,base['discount']*100]
    state=st.session_state
    st.subheader('Interactive scenario')
    st.caption('Changes are relative to approved inputs. Utilization and discount use absolute rates. OPEX scales all cash costs first, then feedstock and utility changes compound. Capacity holds installed equipment fixed.')
    saved=state.setdefault(prefix+'saved',[])
    a,b=st.columns(2)
    a.button('Reset to Baseline',key=prefix+'reset',on_click=restore,args=(prefix,defaults))
    save=b.button('Save Scenario',key=prefix+'save')
    values=[]
    for i,(label,start) in enumerate(zip(LABELS,defaults)):
        s,n=prefix+'s'+str(i),prefix+'n'+str(i)
        low=-95. if i<6 else min(.01,start) if i==6 else 0.
        high=200. if i<6 else 100.
        title=label+(' change (%)' if i<6 else ' (%)')
        left,right=st.columns([3,1])
        state.setdefault(s,start)
        state.setdefault(n,state[s])
        left.slider(title,low,high,step=.01,key=s,on_change=copy_value,args=(s,n))
        values.append(right.number_input(title+' · exact',low,high,step=.1,format='%.4f',
                                         key=n,on_change=copy_value,args=(n,s)))
    case=adjust(base,values)
    st.caption(f"Adjusted selling price · {case['price']:,.4f} OMR/{unit}. Zero inputs remain zero under relative changes. Edit them in Economic Assessment.")
    results,series={},{}
    for name,inputs in [('Baseline',base),('Adjusted',case)]:
        m,rows=calculate(inputs)
        m['OPEX']=m['Annual fixed OPEX (OMR)']+m['Annual variable OPEX (OMR)']
        results[name]=m
        series[name]=pd.DataFrame(cashflow_timeline(m,rows))
    original,trial=results.values()
    if save:
        saved.append((values.copy(),trial[NPV]))
        st.success(f'Scenario {len(saved)} saved for this session.')
    if saved or save:
        with st.expander('Saved scenarios · this session'):
            for j,(values,npv) in enumerate(saved,1):
                st.button(f'Load {j} · NPV {npv:,.0f} OMR',key=prefix+'load'+str(j),
                          on_click=restore,args=(prefix,values))
    st.metric('Adjusted project NPV · OMR',f'{trial[NPV]:,.0f}',delta=f'{trial[NPV]-original[NPV]:+,.0f}')
    compare=[]
    for label,k in METRICS.items():
        x,y=original[k],trial[k]
        compare.append([label]+['—' if v is None else f'{v:,.4f}' for v in (x,y,y-x if None not in (x,y) else None)])
    st.caption(f'Money in OMR · Unit = {unit} · Δ is adjusted minus baseline. A dash indicates no crossing or undefined return.')
    st.dataframe(pd.DataFrame(compare,columns=['Metric','Baseline','Adjusted','Δ']),hide_index=True,height=460)
    flows(series,prefix)
