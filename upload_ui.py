import hashlib
from pathlib import Path
import streamlit as st
from project_reader import extract
from project_import import candidates,normalize,FIELDS,LABEL,DESIGN,ENG,TEXT

def review(state,manual,complete):
    st.caption('PDF, DOCX, XLSX, CSV or TXT · 8 MiB maximum. Use labelled values with units. Do not upload confidential records. Approved project details can be used in research and reports.')
    file=st.file_uploader('Project document',type=['pdf','docx','xlsx','csv','txt'],key='input_document',max_upload_size=8)
    saved=state.get('document_review',{})
    if not file:
        if saved:
            st.info('Using reviewed inputs from '+saved['name']+'. Upload another document to replace them.')
            return saved
        st.stop()
    if file.size>8*1024**2:st.error('Maximum upload 8 MiB.');st.stop()
    data=file.getvalue()
    name=Path(file.name).name[:120]
    token=hashlib.sha256(data+name.encode()).hexdigest()
    if state.get('doc_token')!=token:
        try:
            with st.spinner('Reading tables and labelled project information…'):
                rows,issues=extract(data,Path(file.name).suffix[1:].lower())
            state.update(doc_token=token,doc_rows=rows,doc_issues=issues,doc_fields=candidates(rows),doc_interpreted=False)
        except ValueError as exc:
            st.error(str(exc));st.stop()
    rows=state.doc_rows
    for issue in state.doc_issues[:8]:st.warning(issue)
    if not rows:
        st.error('No readable text. Try a text-searchable PDF or a labelled spreadsheet.');st.stop()
    st.caption(f'{len(rows)} readable lines or table rows. Verify units, scope and any OCR digits. USD converted at 0.3845 OMR/USD. Rates require % or a fraction. Blank fields are excluded.')
    with st.expander('Source text and tables'):
        st.dataframe([{'Source':s,'Text':v} for s,v in rows],hide_index=True)
    if not manual and not state.doc_interpreted:
        st.caption('Optional interpretation sends selected text from the first 60 lines to the configured AI service in one batch. Only exact document excerpts can become candidates.')
        if st.button('Interpret unrecognized fields with AI'):
            state.doc_interpreted=True
            try:state.doc_fields=candidates(rows,complete)
            except Exception:st.warning('AI interpretation unavailable. Deterministic extraction remains available.')
    found=state.doc_fields
    if not found:st.warning('No labelled fields recognized. Use AI interpretation or enter the project details below.')
    reviewed={}
    errors=False
    for group,keys in [('Project definition',DESIGN),('Engineering',ENG),('Investment and economics',set(FIELDS)-DESIGN-ENG)]:
        fields=[k for k in FIELDS if k in keys and k in found]
        if group=='Project definition' and 'unit' not in found and {'capacity','price','energy','water','gas','raw'}.intersection(found):
            unit=st.text_input('Missing production unit · supply to normalize quantities',key=token+'supply_unit')
            if unit.strip():reviewed['unit']=dict(value=normalize('unit',unit,''),status='User entered',basis='Unit supplied during review',links=[])
        if not fields:continue
        st.subheader(group)
        for k in fields:
            choices=found[k]
            prefix=token+k
            unique=list(dict.fromkeys(r['raw'] for r in choices))
            if len(unique)>1 and k not in ('machines','resources','technology'):
                st.warning('Conflicting or repeated values for '+LABEL[k]+'. Select a source or exclude this field.')
                for r in choices[:12]:st.text(r['source']+' · '+r['raw'])
                pick=st.selectbox('Resolve '+LABEL[k],['Exclude']+unique,index=None,key=prefix+'choice')
                if pick is None:errors=True;continue
                if pick=='Exclude':continue
                choices=[r for r in choices if r['raw']==pick]
            raw='; '.join(dict.fromkeys(r['raw'] for r in choices))
            origin=name+' · '+', '.join(r['source'] for r in choices[:10])
            st.text(origin+' · '+('AI-matched excerpt' if choices[0]['ai'] else 'Uploaded')+' · '+raw)
            value=st.text_input(LABEL[k],value=raw,key=prefix+hashlib.sha256(raw.encode()).hexdigest()).strip()
            if not value:continue
            unit=reviewed.get('unit',{}).get('value','')
            try:v=normalize(k,value,unit)
            except ValueError as exc:
                st.error(str(exc)+'. Edit or clear this field.');errors=True;continue
            if k not in TEXT:st.caption(f'Normalized · {v:,.8g} '+target(k,unit))
            reviewed[k]=dict(value=v,raw=raw,status='Uploaded · reviewed' if raw==value else 'User edit of uploaded value',
                             basis=origin+' · original '+raw+' · reviewed '+value,links=[])
    if reviewed.get('debt_share',{}).get('value',0)>0 and 'loan_years' in reviewed and not 1<=reviewed['loan_years']['value']<=reviewed.get('years',{}).get('value',100):
        errors=True;st.error('Loan duration must fit the project lifetime.')
    missing=[LABEL[k] for k in FIELDS if k not in reviewed]
    with st.expander('Missing or excluded fields'):
        st.write(', '.join(missing))
    st.caption('Missing design values will use existing web research in automatic mode. Engineering and finance gaps are assessed at their normal stages. Review all recommendations before adoption.')
    if 'name' not in reviewed:
        title=st.text_input('Project name for this assessment',value=reviewed.get('product',{}).get('value',''),key=token+'title')
        if title.strip():reviewed['name']=dict(value=title.strip(),status='User entered',basis='Name supplied during review',links=[])
        else:errors=True
    for label,keys in [('engineering',ENG),('economic',set(FIELDS)-ENG-DESIGN)]:
        if keys.intersection(reviewed) and not st.checkbox('Include reviewed '+label+' inputs for stage approval',key=token+label+'confirm'):errors=True
    result=dict(name=name,token=token,fields=reviewed)
    if st.button('Apply reviewed inputs',disabled=errors,type='primary'):
        for k in DESIGN:
            v=reviewed.get(k,{}).get('value','' if k in TEXT else None)
            state['definition_'+k]=100*v if k=='utilization' and v is not None else v
        for k in ('identified_name','recommendations','ai_applied','research_batch','overview','routes','feedstock','budget'):
            state.pop('definition_'+k,None)
        state.document_review=result
        state.doc_research=not manual and bool((DESIGN-{'preferred'})-reviewed.keys())
        saved=result
    if errors or result!=saved:st.stop()
    return result

def target(k,unit):
    from project_import import RATES,YEARS
    if k in RATES:return 'fraction'
    if k in YEARS:return 'years'
    if k in ('labor','maintenance','land','overhead','opex'):return 'OMR/year'
    if k in ('price','raw','other','logistics','byproduct','waste'):return 'OMR/'+unit
    return {'capacity':unit+'/year','hours':'h/year','energy':'kWh/'+unit,'gas':'m³/'+unit,
            'water':'m³/'+unit,'tariff':'OMR/kWh','gas_price':'OMR/m³','water_price':'OMR/m³'}.get(k,'OMR')

def align(proposed,inputs,locked):
    """Reconcile approved all-in totals by scaling only remaining estimated components."""
    from investment_preview import cost_breakdown,CAPITAL,FIXED,VARIABLE
    for index,(key,scope) in enumerate([('capex',set(CAPITAL)),('opex',set(FIXED)|set(VARIABLE)|{'tariff','gas_price','water_price'})]):
        if key not in inputs:continue
        total=inputs[key]['value']
        adjustable=(scope & proposed.keys())-locked
        def scaled(f):
            return {**proposed,**{k:{**proposed[k],'value':proposed[k]['value']*f} for k in adjustable}}
        floor=cost_breakdown(scaled(0))[index]['total']
        estimate=cost_breakdown(proposed)[index]['total']
        if estimate is None:raise ValueError('Complete the cost breakdown before reconciling totals.')
        if abs(estimate-total)<.005:continue
        if total<=floor or estimate<=floor:raise ValueError('Uploaded '+key.upper()+' conflicts with fixed inputs or leaves no allowance for estimated lines. Review scope or use as a comparator.')
        factor=(total-floor)/(estimate-floor)
        proposed=scaled(factor)
        for k in adjustable:
            row=proposed[k]
            if not row['value']:continue
            proposed[k]=dict(value=row['value'],status='Preliminary allocation from uploaded total',
                             basis=f"{inputs[key]['basis']} · scaled {k} by {factor:.6g} from {row['basis']}",links=row.get('links',[]))
    return proposed
