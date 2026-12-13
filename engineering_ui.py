"""Streamlit Step 4. Keep speculative choices separate from the approved line."""
import json
import logging
from hashlib import sha256
from urllib.parse import urlsplit
import pandas as pd
import streamlit as st

from engineering_screen import route_error,conflict
from engineering_research import discover, paths, suggest, ACTION, BAD
from process_design import (matrix, metrics, WEIGHTS, design_context, design_package,
                            profile_for, concept, inherited_specification)


def signature(value):
    return sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]


def invalidate(state):
    for key in ('investment','investment_v54','investment_v55','investment_v588','investment_review',
                'additional_cost_evidence','approved_estimates','recommendations','alternatives','scenarios',
                'sensitivity','sensitivity_thresholds','risk_register','market_comparisons','market_matrix','selected_market'):
        state.done.pop(key,None)
    for key in ('investment_draft','scenario_draft','market_plant_baseline','market_plant_basis','economic_original_baseline'):
        state.pop(key,None)
    state.a={}
    state.basis={}
    state['manual_inputs']={}


def controls(ctx,key,previous,selected,ratings):
    profile=profile_for(ctx['product']) or profile_for(ctx['project'])
    unit=ctx['unit']
    params={}
    def measured(k,label,maximum=None,scale=1,minimum=0.):
        v=previous.get(k)
        value=st.number_input(label,min_value=minimum,max_value=maximum,
                              value=float(v*scale) if v is not None else None,
                              key=f'{key}_{k}',format='%.5f',placeholder='Leave blank to retain the calculation')
        if value is not None:
            params[k]=value/scale
    with st.expander('Equipment sizing and supplier data'):
        st.caption('Enter duties on a common final-output equivalent basis. The line rate is used unless you supply a stage duty. Include recycle and losses before specifying a higher duty. One package per stage is provisional until rated.')
        params['packages']={}
        for i,(stage,option) in enumerate(selected.items()):
            st.markdown(f"**{stage} · {option['equipment']}**")
            data={}
            for field,label in [('duty',f'Design duty ({unit}/h)'),('rating',f'Unit rating ({unit}/h)'),
                                ('power','Operating load per unit (kW)'),('price','Bare price per unit (OMR)')]:
                value=st.number_input(label,min_value=0. if field=='power' else .00001,format='%.5f',
                        value=ratings.get((stage,option['name']),{}).get(field,previous.get('packages',{}).get(stage,{}).get(field)),key=f'{key}_{i}_{field}')
                if value is not None:data[field]=value
            params['packages'][stage]=data
        for field,label in [('price','Prices cover all equipment without overlap'),('power','Power covers the full line including auxiliaries')]:
            if all(field in data for data in params['packages'].values()):
                params['complete_'+field]=st.checkbox(label,value=previous.get('complete_'+field,False),key=key+field+'_all')
    with st.expander('Measured inputs and supplier costs'):
        st.caption('Use the complete selected line at design duty. Partial equipment quotes and installed costs must stay separate from bare equipment.')
        measured('storage','Product storage buffer (hours, optional)')
        if profile=='brick':
            measured('dry_yield','Dry clay-to-product yield (%)',100.,100,.01)
            measured('forming_water','Net added water (kg/kg dry feed)')
            measured('gas_lhv','Natural gas lower heating value (MJ/m³)',None,1000,.01)
        elif profile:
            measured('water_recovery','Overall process-water recovery (%)',100.,100,.01)
        else:
            measured('yield','Saleable yield from main feed (%) · same units',100.,100,.01)
        measured('equipment','Bare equipment for the full line (OMR)',minimum=.01)
        measured('maintenance','Annual maintenance for the full line (OMR/year)')
        measured('other','Other variable cost excluding utilities and feed (OMR/'+unit+')')
        measured('energy','Total line electricity (kWh/'+unit+')')
        measured('water','Total line water (m³/'+unit+')')
        measured('gas','Total line gas (m³/'+unit+')')
    return params


def references(options):
    for o in options:
        st.markdown('**'+o['name']+'**')
        st.write(o.get('warning') or o.get('purpose') or o['quality'])
        if o.get('excerpt'):
            st.caption(o['source_kind']+' · '+o['excerpt'])
        for url in o['sources']:
            st.markdown(f"[{urlsplit(url).hostname} · technical reference]({url})")
        for field,obs in o.get('observations',{}).items():
            st.caption(f"{field}: {obs['quote']} · {obs['basis']}")
            for url in obs['links']:st.markdown(f'[Comparator source]({url})')
        if not o['sources']:
            st.caption('Conceptual equipment choice. Confirm commercial references, performance and cost with suppliers.')


def render(state,ask,register,go):
    definition=state.project_definition
    market=state.done.get('commercial_basis',{})
    saved=state.done.get('engineering',{}).get('selected_route',{})
    base=signature([definition,market,state.site])
    spec=state.get('grade_'+base,saved.get('context',{}).get('specification') or inherited_specification(definition))
    with st.expander('Approved basis and product specifications'):
        st.write(f"{definition['product']} · {state.site} · {market.get('channel') or 'Market under review'}")
        if market.get('scope'):st.write(market['scope'])
        with st.form('specs_'+base):
            st.caption('Automatically inherited from Project Definition. Edit only if a more precise grade or delivery requirement is known.')
            new=st.text_input('Grade, target size or delivery specification (optional override)',value=spec)
            if st.form_submit_button('Apply specification'):
                state['grade_'+base]=spec=new.strip()
    ctx=design_context(definition,market,state.site,spec)
    key='eng74_'+signature([ctx,state.get('manual',False)])
    st.caption(f"{ctx['product']} · {ctx['capacity']:,.2f} {ctx['unit']}/year · {ctx['capacity']/ctx['hours']:,.3f} {ctx['unit']}/h at nameplate")
    if key not in state:
        with st.spinner('Reviewing production routes and equipment for each duty…'):
            urls={url for item in definition['approved_inputs'].values() for url in item.get('links',[])}
            sources=[r for r in state.sources if r['url'] in urls or r.get('topic') in ('identity','project','definition','capacity')]
            state[key]=discover(ctx,ask,register,state.get('manual',False),sources)
    study=state[key]
    stages=study['stages']
    st.caption(study['mode'])
    if not state.get('manual') and st.button('Retry engineering research'):
        state.pop(key,None)
        state.pop(key+'_advice',None)
        st.rerun()
    with st.expander('Define a process manually',expanded=not bool(stages)):
        st.caption('One stage per line, in flow order. Use stage | technology | equipment | resources | quality check | environmental control.')
        with st.form('manual_'+key):
            text=st.text_area('Manual process and equipment')
            if st.form_submit_button('Use manual stages'):
                manual={}
                for line in text.splitlines():
                    fields=[v.strip() for v in line.split('|')]
                    if len(fields)!=6 or any(not v or BAD.search(v) for v in fields) or not ACTION.search(fields[1]) or not ACTION.search(fields[2]):
                        st.error('Supply six fields and identify a unit operation and its equipment.')
                        return
                    stage,name,equipment,resource,quality,impact=fields
                    manual.setdefault(stage,[]).append(concept(name,equipment,resource,quality,impact,'2222222','User-defined duty'))
                if manual:
                    state[key]={'stages':manual,'mode':'Manual route · neutral screening classes until verified','sources':[]}
                    state.pop(key+'_advice',None)
                    st.rerun()
    if study.get('unresolved'):
        st.warning('Evidence gaps for proposed duties: '+', '.join(study['unresolved'])+'. Verify the sequence before approval.')
    if not stages:
        st.warning('No supported process sequence was identified. Refine the specification, retry research or enter the process manually.')
        return
    st.caption('Preliminary screening only. Confirm outstanding capacity, grade, utilities and stream conditions with suppliers before procurement.')
    prefix=key+signature(stages)
    # Widget keys are route-specific. Retain supplier ratings by duty and technology
    # for the next suggestion without modifying the cached study or price transfers.
    ratings=state.setdefault(prefix+'_ratings',{})
    def rated(stage,o):
        return {**o,**ratings.get((stage,o['name']),{})}
    screened={s:[rated(s,o) for o in opts] for s,opts in stages.items()}
    with st.expander('Compare process routes and scoring assumptions'):
        st.dataframe(pd.DataFrame(paths(screened,ctx)),hide_index=True,width='stretch')
        st.caption('Each alternative changes one duty at constant output. The route score averages stage scores. Confirm interface compatibility before approval.')
        st.write('Weights · '+' · '.join(f'{k} {v}%' for k,v in WEIGHTS.items()))
        st.caption('Scores use weighted criterion points divided by 100. Higher is better. Same-duty capital and operating burdens are relative screening estimates. Complexity reflects components and controls. Operating burden averages energy and service effort. Each can shift one class with feed, duty or supplier scope. These indices cannot be booked as OMR.')
        st.caption('High throughput favors continuous operations. The screening break is 5 tonnes/h for mass inputs. Precision and export requirements increase the penalty for limited quality control. Established options rank ahead of demonstration and prototype technologies. A technology mention is not proof of commercial maturity.')
        st.caption('Scoring assumptions: low, medium and high burdens receive 9, 6 and 3 points. Service and electricity are averaged for operating cost. Maturity uses 9 for established operation, 6 for unconfirmed options and 5 for lower TRL. These are screening judgments with at least one class of uncertainty.')
        for row in study['sources']:
            st.markdown(f"[{row['title']}]({row['url']})")
    requested=st.button('Suggest using AI',type='primary',disabled=bool(state.get('manual')))
    if requested or (not state.get('manual') and key+'_advice' not in state and not saved and not study['mode'].startswith('Manual')):

        with st.spinner('Checking route compatibility and commercial readiness…'):
            before=dict(state.get('ai_usage',{}))
            try:
                advice=suggest(ctx,{**study,"stages":screened},ask)
            finally:
                counts=state.get('ai_usage',{})
                logging.getLogger('feasibility.engineering').warning(
                    'recommendation provider requests=%d cache_hits=%d rate_limits=%d',
                    *(counts.get(k,0)-before.get(k,0) for k in ('http_requests','cache_hits','rate_limits')))
        state[key+'_advice']=advice
        for stage,value in advice[0].items():
            if state.get(prefix+stage)!=value:
                state[prefix+stage+value+'_accept']=False
            state[prefix+stage]=value
    advice=state.get(key+'_advice')
    if st.button('Approve all stages', key=prefix+'_approve_all'):
        for stage,options in stages.items():
            names=[o['name'] for o in options]
            prior=saved.get('stage_technologies',{}).get(stage)
            name=state.get(prefix+stage,prior if prior in names else names[0])
            if name in names:
                state[prefix+stage+name+'_accept']=True
    selected={}
    acknowledged=[]
    for idx,(stage,options) in enumerate(stages.items(),1):
        names=[o['name'] for o in options]
        prior=saved.get('stage_technologies',{}).get(stage)
        with st.container(border=True):
            name=st.selectbox(f'{idx:02d} · {stage}',names,index=names.index(prior) if prior in names else 0,key=prefix+stage)
            o=next(o for o in options if o['name']==name)
            selected[stage]=o
            st.caption(f"{matrix(o,ctx)['Score / 10']:.2f}/10 · {o['trl']} · {o['quality']}")
            with st.expander('Technology comparison · '+stage):
                st.dataframe(pd.DataFrame([dict(matrix(v,ctx),Screening=conflict(rated(stage,v),ctx) or 'Provisional') for v in options]),hide_index=True,width='stretch')
                st.dataframe(pd.DataFrame([{'Technology':v['name'],**metrics(v,ctx)} for v in options]),hide_index=True,width='stretch')
                if len(options)==1:
                    st.caption('One applicable mechanism retained. No equivalent alternative was substantiated.')
                references(options)
            acknowledged.append(st.checkbox('Approve '+stage,value=prior==name and saved.get('context')==ctx,key=prefix+stage+name+'_accept'))
    choices={s:o['name'] for s,o in selected.items()}
    if advice and not advice[0]:
        st.warning(advice[1])
    elif advice and advice[0]!=choices:
        st.caption('Manual changes supersede the previous suggestion.')
    selected_key=prefix+signature(choices)
    prev=saved.get('assumptions',{}) if saved.get('stage_technologies')==choices and saved.get('context')==ctx else {}
    params=controls(ctx,selected_key,prev,selected,ratings)
    for stage,data in params['packages'].items():
        if data.get('rating'):
            ratings[stage,choices[stage]]={k:data[k] for k in ('rating','duty') if k in data}
        else:
            ratings.pop((stage,choices[stage]),None)
    issue=route_error({s:rated(s,o) for s,o in selected.items()},ctx)
    reason='Reviewed selection. '+' '.join(f"{s}: {o['quality']}." for s,o in selected.items())
    if issue:
        st.error(issue)
    elif advice and advice[0]==choices:
        reason=advice[1]
        st.info(('AI recommendation · ' if advice[2] else 'Engineering ranking fallback · AI unavailable · ')+reason)
    route=design_package(ctx,selected,params,reason)
    st.subheader('Process and equipment')
    st.dataframe(pd.DataFrame(route['stage_table']),hide_index=True,width='stretch')
    with st.expander('Preliminary equipment schedule'):
        for machine in route['equipment_schedule']:
            st.write(f"{machine['count']} × {machine['equipment']}")
            st.caption(machine['basis'])
            if 'power' in machine:st.caption(f"Operating load: {machine['power']:,.2f} kW")
            if 'price' in machine:st.caption(f"Bare equipment: {machine['price']:,.2f} OMR")
    with st.expander('Block flow diagram (BFD)'):
        st.graphviz_chart(route['bfd'])
        st.download_button('Download diagram source',route['bfd'],'process.dot','text/plain')
    with st.expander('Design quantities, costs and assumptions'):
        st.caption('Line throughput is based on nameplate. Upstream duties require yield, recycle and vendor checks. Utilization applies once to annual totals.')
        st.dataframe(pd.DataFrame(route['quantities'])[['quantity','value','unit','basis']],hide_index=True,width='stretch')
        for q in route['quantities']:
            for url in q['links']:st.markdown(f"[{q['quantity']} · reference]({url})")
        for note in route['limitations']:st.write(note)
        if route['installed_packages']:
            st.dataframe(pd.DataFrame(route['installed_packages']),hide_index=True,width='stretch')
        for field,v in route['engineering_transfer'].items():
            st.write(f"{field.title()} · {v['value']:,.4f} {v['unit']} · {v['basis']}")
    if not all(acknowledged):
        st.caption('Approval requires review of: '+', '.join(s for s,ok in zip(stages,acknowledged) if not ok)+'.')
    if issue:
        st.caption('Resolve the technical compatibility issue above before approval.')
    if st.button('Approve engineering assessment',type='primary',disabled=bool(issue) or not all(acknowledged)):
        if route!=saved:invalidate(state)
        state.route=route['name']
        state.route_supported=all(o.get('sources') and metrics(o,ctx)['Maturity']>=9 for o in selected.values())
        state.done['engineering']={'selected_route':route,'stages':stages,'research':study['sources']}
        saved=route
    if not issue and saved==route and all(acknowledged):
        st.success('Engineering basis saved for Investment Estimation.')
        if st.button('Continue to Investment Estimation'):go(4)
