import streamlit as st, pandas as pd, json, html, requests, time
from pathlib import Path
from economics import calculate
from research import collect,context
from cloud_ai import complete,configuration
ROOT=Path(__file__).parent
st.set_page_config(page_title='FeasibilityAI | Oman',layout='wide')
st.title('FeasibilityAI | Oman');
if not configuration()[0]: st.info('Cloud AI is not configured yet. Select an illustrative case to explore the financial model.');
st.caption('Industrial investment intelligence / CHPE5412')
cases=json.loads((ROOT/'data/cases.json').read_text()); sources_file=ROOT/'data/oman_sources.json'
with st.sidebar:
 mode=st.selectbox('Workspace basis',['New industrial project']+list(cases));project=st.text_input('Project title', '' if mode=='New industrial project' else mode,key='title_'+mode);unit=st.text_input('Saleable unit','tonne');site=st.selectbox('Candidate location',['Sohar','Duqm','Salalah','Rusayl (Muscat)','Sur','Nizwa','Other']);run=st.button('Research live sources',type='primary');section=st.radio('Workspace',['Project & research','Engineering','Location comparison','Investment model','Scenarios & sensitivity','Decision & report','Source library'])
if st.session_state.get('project_key')!=(mode,project,unit):
 for k in ['a','sources','analysis','errors','site_inputs','basis','route','site_answer','site_editor','proposals','proposal_selection']:st.session_state.pop(k,None)
 st.session_state.project_key=(mode,project,unit)
if 'a' not in st.session_state:st.session_state.a=dict(cases[mode]) if mode in cases else {};st.session_state.basis={k:'Illustrative test assumption; not market evidence' for k in st.session_state.a}
if run and project:
 with st.spinner('Searching public web and academic abstracts…'):
  start=time.monotonic();st.session_state.sources,st.session_state.errors=collect(project);st.session_state.elapsed=time.monotonic()-start
sources=st.session_state.get('sources',[]);a=st.session_state.a;basis=st.session_state.basis
st.caption(f'{len(sources)} retrieved records | '+('Illustrative case study' if mode in cases else 'Custom project'))
def ai(prompt):
 return complete(prompt)
def ask_json(prompt):
 return json.loads(complete(prompt+' Return a JSON object only.',json_mode=True))
def metrics(a):
 try:return calculate(a)
 except (KeyError,ValueError,ZeroDivisionError) as e:return None,[]
m,rows=metrics(a)
zero_fallbacks=[k for k in a if 'UNRESOLVED ZERO FALLBACK' in basis.get(k,'')]
if zero_fallbacks: st.warning('Incomplete screening: unresolved zero placeholders for '+', '.join(zero_fallbacks)+'. Do not rely on profitability or investment recommendations.')
if section=='Project & research':
 st.header('Project definition and live evidence');st.write('Enter a project title, choose a saleable unit, and run research. Review all numerical assumptions before relying on results.')
 if sources:st.dataframe(pd.DataFrame(sources)[['id','topic','title','url','kind']],hide_index=True);st.caption(f"Search stage: {st.session_state.get('elapsed',0):.1f} seconds")
 if st.button('AI proposes preliminary numerical assumptions',disabled=not bool(project)):
  with st.spinner('Interpreting retrieved evidence in parameter groups…'):
   proposals={}; failures=[]
   groups=[{'capacity':'units/year','utilization':'fraction','hours':'hours/year','years':'years','equipment':'OMR','installation':'OMR','construction':'OMR','infrastructure':'OMR','working_capital':'OMR','contingency':'fraction','import_share':'fraction'}, {'raw':'OMR/unit','logistics':'OMR/unit','other':'OMR/unit','energy':'kWh/unit','tariff':'OMR/kWh','water':'m3/unit','water_price':'OMR/m3','gas':'m3/unit','gas_price':'OMR/m3','labor':'OMR/year','maintenance':'OMR/year','land':'OMR/year','overhead':'OMR/year'}, {'price':'OMR/unit','byproduct':'OMR/unit','customs':'fraction','vat':'fraction','vat_recovery':'fraction','tax':'fraction','tax_holiday':'years','debt_share':'fraction','interest':'fraction','loan_years':'years','discount':'fraction'}]
   for group in groups:
    try:
     result=ask_json(f'Preliminary screening for {project}, saleable unit {unit}, site {site}. Return exactly one JSON object mapping each parameter name to an object with numeric value, basis (short explanation), and source_ids (list). Parameters and units: {group}. Use evidence where applicable; otherwise give a reasonable project-specific illustrative engineering or financial assumption, explicitly labeled estimate, or null if not defensible. Never invent source IDs. Rates are fractions, not percentages. Annual costs are totals. Integer years; loan term must not exceed project life. Evidence: '+context(sources)[:8500])
     values=result.get('values',result); bases=result.get('basis',{})
     for k,u in group.items():
      item=values.get(k); detail=item if isinstance(item,dict) else {}; v=detail.get('value') if detail else item
      if isinstance(v,str):
       try: v=float(v.replace(',',''))
       except ValueError: continue
      if isinstance(v,bool) or not isinstance(v,(int,float)) or not __import__('math').isfinite(v) or v<0: continue
      if u=='fraction' and v>1: continue
      if k in ('years','loan_years','tax_holiday') and v!=int(v): continue
      if k in ('capacity','utilization','hours','years','loan_years') and v<=0: continue
      if k=='hours' and v>8760 or k=='years' and v>100: continue
      proposals[k]={'Parameter':k,'Value':float(v),'Unit':u,'Basis':'Unverified AI proposal: '+str(detail.get('basis',bases.get(k,'No basis supplied'))),'Source IDs (unverified)':str(detail.get('source_ids',[]))}
    except Exception as e: failures.append(str(e))
   missing={k:u for group in groups for k,u in group.items() if k not in proposals}
   if missing:
    try:
     retry=ask_json(f'For {project} at {site}, saleable unit {unit}, fill missing parameters {missing}. Existing proposals: {json.dumps(proposals)}. Return mapping of parameter to object with value, basis, source_ids. Use zero for non-applicable costs or consumption, explaining why; otherwise provide defensible preliminary estimate or null. Rates are fractions. Evidence: '+context(sources)[:6000])
     for k,u in missing.items():
      item=retry.get('values',retry).get(k); detail=item if isinstance(item,dict) else {}; v=detail.get('value') if detail else item
      if isinstance(v,bool): continue
      try: v=float(v)
      except (TypeError,ValueError): continue
      if not __import__('math').isfinite(v) or v<0 or (u=='fraction' and v>1): continue
      if k in ('years','loan_years','tax_holiday') and v!=int(v): continue
      if k in ('capacity','utilization','hours','years','loan_years') and v<=0: continue
      if (k=='hours' and v>8760) or (k=='years' and v>100): continue
      proposals[k]={'Parameter':k,'Value':v,'Unit':u,'Basis':'Unverified AI follow-up: '+str(detail.get('basis','No basis supplied')),'Source IDs (unverified)':str(detail.get('source_ids',[]))}
    except Exception as e: failures.append(str(e))
   for group in groups:
    for k,u in group.items():
     if k not in proposals and k not in ('capacity','utilization','hours','years','loan_years'):
      proposals[k]={'Parameter':k,'Value':0.0,'Unit':u,'Basis':'UNRESOLVED ZERO FALLBACK — missing estimate; not evidence of zero cost or consumption. Screening only.','Source IDs (unverified)':'[]'}
   st.session_state.pop('proposal_selection',None)
   st.session_state.proposals=proposals
   if proposals: st.success(f'{len(proposals)} numerical proposals generated. Review and approve below.')
   else: st.warning('No usable numerical proposals returned. No assumptions changed.')
   for failure in failures: st.warning(failure)
 if st.session_state.get('proposals'):
  st.subheader('Review AI numerical proposals')
  st.warning('All proposals are unverified screening assumptions. Check units, evidence and suitability before approval.')
  proposed=st.session_state.proposals
  st.dataframe(pd.DataFrame(list(proposed.values())),hide_index=True)
  selected=st.multiselect('Parameters to apply',list(proposed),default=list(proposed),key='proposal_selection')
  if st.button('Approve and apply selected assumptions',disabled=not bool(selected)):
   candidate={**a,**{k:proposed[k]['Value'] for k in selected}}
   if 'years' in candidate and 'loan_years' in candidate and candidate['loan_years']>candidate['years']: st.error('Loan term exceeds project lifetime. Exclude one of these proposals and correct it in Investment model.')
   else:
    for k in selected: a[k]=proposed[k]['Value'];basis[k]=proposed[k]['Basis']+' | Source IDs: '+proposed[k]['Source IDs (unverified)']
    st.success(f'{len(selected)} assumptions applied. Open Investment model to review calculations.')
 if st.session_state.get('errors'):st.expander('Search diagnostics').write(st.session_state.errors)
elif section=='Engineering':
 st.header('Technology alternatives and conceptual process design')
 if st.button('Generate engineering options',disabled=not bool(project)):
  try:
   with st.spinner('AI is comparing technologies…'):st.session_state.analysis=ask_json(f'For {project} in Oman propose two actual alternative routes, compare maturity and limitations. Return object with routes array, each with name, reason, limitations, equipment (list of strings in process order), refs (source IDs), and risks array with hazard, consequence, mitigation. Preliminary hypotheses, not verified. '+context(sources,['routes','operations','risk'])[:4500])
  except Exception as e:st.error(str(e))
 result=st.session_state.get('analysis',{});routes=[r for r in result.get('routes',[]) if isinstance(r,dict) and r.get('name')];
 if routes:
  st.dataframe(pd.DataFrame(routes),hide_index=True);r=routes[st.selectbox('Preferred route',range(len(routes)),format_func=lambda i:routes[i]['name'])];st.session_state.route=r['name'];items=r.get('equipment',[]);dot='digraph { rankdir=LR; node [shape=box, style=rounded]; '+''.join(f'n{i} [label={json.dumps(str(x))}];' for i,x in enumerate(items)) + ''.join(f'n{i}->n{i+1};' for i in range(len(items)-1))+'}';st.graphviz_chart(dot);st.caption('Conceptual equipment sequence only; not a validated PFD or P&ID.');st.download_button('Download diagram source',dot,'process.dot')
 else:st.info('Generate project-specific options using cloud AI. No route is preselected.')
 st.subheader('Risk register');st.dataframe(pd.DataFrame(result.get('risks',[])),hide_index=True)
elif section=='Location comparison':
 st.header('Compare industrial locations');st.caption('Enter site-specific quotations or sourced assumptions. No zone incentives are assumed automatically.')
 keys=['land','tariff','water_price','gas_price','infrastructure','tax','tax_holiday','customs','logistics'];initial=pd.DataFrame([{'Site':s,**{k:None for k in keys},'Evidence / conditions':''} for s in ['Sohar','Duqm','Salalah','Rusayl (Muscat)','Sur','Nizwa']]);df=st.data_editor(st.session_state.get('site_inputs',initial),key='site_editor',hide_index=True);st.session_state.site_inputs=df
 results=[]
 for _,r in df.iterrows():
  if all(pd.notna(r[k]) for k in keys):
   mm,_=metrics({**a,**{k:float(r[k]) for k in keys}})
   if mm:results.append({'Site':r['Site'],'NPV (OMR)':mm['NPV, project (OMR)'],'TCI (OMR)':mm['TCI (OMR)']})
 if results:st.dataframe(pd.DataFrame(results).sort_values('NPV (OMR)',ascending=False));st.bar_chart(pd.DataFrame(results).set_index('Site')['NPV (OMR)'])
 if st.button('AI research site trade-offs'):
  try:st.session_state.site_answer=ai(f'Compare named Oman industrial zones for {project}. Discuss feedstock, utilities, logistics, land, incentives and uncertainty. Cite source IDs only if supported. '+context(sources,['sites','tariffs'])[:4500])
  except Exception as e:st.error(str(e))
 st.write(st.session_state.get('site_answer',''))
elif section=='Investment model':
 st.header('Design basis and investment assumptions');st.caption('Rates are fractions: 0.15 = 15%. Capacity is nameplate annual output; utilization determines actual output. All costs exclude recoverable VAT.')
 template=next(iter(cases.values()));groups={'Project specification':['capacity','utilization','hours','years'],'Capital expenditure':['equipment','installation','construction','infrastructure','working_capital','contingency','import_share'],'Operating expenditure':['raw','logistics','other','energy','tariff','water','water_price','gas','gas_price','labor','maintenance','land','overhead'],'Revenue':['price','byproduct'],'Tax & finance':['customs','vat','vat_recovery','tax','tax_holiday','debt_share','interest','loan_years','discount']}
 with st.form('assumptions'):
  new={};nb={}
  for group,keys in groups.items():
   with st.expander(group,expanded=True):
    for k in keys:
     c1,c2=st.columns([1,2]);new[k]=c1.number_input(k.replace('_',' ').title(),min_value=0.,value=float(a[k]) if k in a else None,format='%.6f');nb[k]=c2.text_input('Basis / source for '+k,basis.get(k,''))
  if st.form_submit_button('Apply assumptions'):
   if any(new[k] is not None and new[k]>1 for k in ['utilization','import_share','vat_recovery','debt_share','tax','vat','customs','interest','discount']):st.error('Fractional rates must be between 0 and 1.')
   elif any(new[k] is not None and new[k]!=int(new[k]) for k in ['years','loan_years','tax_holiday']) or (new['loan_years'] is not None and new['years'] is not None and not 1<=new['loan_years']<=new['years']):st.error('Check integer lifetime, tax holiday and financing period.')
   else:st.session_state.a={k:v for k,v in new.items() if v is not None};st.session_state.basis=nb;st.rerun()
 if m:
  st.dataframe(pd.DataFrame([{'Indicator':k,'Value':v} for k,v in m.items()]),hide_index=True);st.line_chart(pd.DataFrame(rows).set_index('year')[['project_cash','equity_cash','cumulative']]);st.dataframe(pd.DataFrame(rows),hide_index=True)
 else:st.warning('Complete the assumptions to calculate all indicators. Missing: '+', '.join(k for k in template if k not in a))
elif section=='Scenarios & sensitivity':
 st.header('Investment uncertainty')
 if m:
  spread=st.slider('Stress variation (%)',5,40,20)/100;sc=[]
  for name,f in [('Pessimistic',-spread),('Realistic',0),('Optimistic',spread)]:
   b=dict(a);b['price']*=1+f
   for k in ['equipment','raw','tariff']:b[k]*=1-f
   sc.append({'Scenario':name,**calculate(b)[0]})
  st.dataframe(pd.DataFrame(sc),hide_index=True);st.bar_chart(pd.DataFrame(sc).set_index('Scenario')['NPV, project (OMR)']);sens=[]
  for k in ['price','equipment','raw','tariff','utilization']:
   for f in [-spread,spread]:
    b=dict(a);b[k]*=1+f
    if k=='utilization':b[k]=min(1,b[k])
    sens.append({'Parameter':k,'Variation':f,'NPV':calculate(b)[0]['NPV, project (OMR)']})
  st.dataframe(pd.DataFrame(sens));st.bar_chart(pd.DataFrame(sens).pivot(index='Parameter',columns='Variation',values='NPV'))
 else:st.info('Complete the investment assumptions first.')
elif section=='Decision & report':
 st.header('Preliminary investment decision');st.write('Selected site:',site,'| Route:',st.session_state.get('route','Not selected'))
 if m and not zero_fallbacks:st.subheader('Conditional further study' if m['NPV, project (OMR)']>0 else 'Reconsider investment assumptions');st.write(m);st.warning('Not investment approval. Verify assumptions, site and technical feasibility.')
 else:st.warning('Insufficient verified assumptions for a decision; unresolved zero placeholders must be resolved.')
 report={'project':project,'unit':unit,'site':site,'route':st.session_state.get('route'),'assumptions':a,'basis':basis,'unresolved_zero_fallbacks':zero_fallbacks,'metrics':m,'cashflows':rows,'engineering':st.session_state.get('analysis',{}),'sources':sources};st.download_button('Download assessment JSON',json.dumps(report,indent=2),'assessment.json');st.download_button('Download printable report','<html><meta charset=utf-8><h1>Preliminary feasibility assessment</h1><p>Unverified assumptions require review.</p>'+''.join('<h2>'+html.escape(k)+'</h2><pre style="white-space:pre-wrap">'+html.escape(json.dumps(v,indent=2))+'</pre>' for k,v in report.items())+'</html>','report.html','text/html')
else:
 st.header('Source library and Oman parameter register');st.dataframe(pd.DataFrame(json.loads(sources_file.read_text())),hide_index=True)
 for s in sources:
  with st.expander(f"[{s['id']}] {s['title']}"):st.write('Research section:',s['topic'],'| Retrieved:',s['accessed']);st.write(s['text']);st.link_button('Open source',s['url'])
 st.subheader('Updateable parameter register');register=ROOT/'data/parameter_register.csv';df=pd.read_csv(register) if register.exists() else pd.DataFrame(columns=['Parameter','Value','Unit','Location','Source URL','Effective date','Conditions']);edited=st.data_editor(df,num_rows='dynamic');
 st.download_button('Export updated register',edited.to_csv(index=False),'parameter_register.csv','text/csv');st.caption('Cloud sessions are temporary. Download your register to retain changes.'); uploaded=st.file_uploader('Restore a saved parameter register',type=['csv']);
 if uploaded is not None: st.dataframe(pd.read_csv(uploaded),hide_index=True)
if section!='Source library':
 st.divider();st.subheader('Ask FeasibilityAI');q=st.text_input('Question about '+section);live=st.checkbox('Search fresh sources for this question');
 if st.button('Answer',disabled=not bool(q.strip())):
  try:
   with st.spinner('Preparing answer…'):
    extra=collect(project,extra=q)[0] if live else [];st.session_state['answer_'+section]=ai(f'Answer {q} for {project}. Current assumptions {a}. Explain uncertainty and cite relevant evidence IDs. '+context(extra or sources)[:4000]);
    if extra:st.write([(s['id'],s['url']) for s in extra])
  except Exception as e:st.error('AI unavailable: '+str(e))
 st.write(st.session_state.get('answer_'+section,''))
