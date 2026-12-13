import io,zipfile,json,pytest
from project_reader import extract
from project_import import normalize,candidates
from test_feasibility import fixture
from investment_preview import cost_breakdown
from upload_ui import align

SAMPLE=[('Project name','Sohar clay brick plant'),('Sector','Ceramics'),('Product','Clay bricks'),
        ('Location','Sohar'),('Annual capacity','50,000 tonnes/year'),('Operating hours','8000 h/year'),
        ('Utilization','85%'),('Project lifetime','20 years'),('Technology','Vacuum extrusion'),
        ('Equipment','Roll crusher and kiln'),('Resources','Clay and water'),('Electricity','75 kWh/t'),
        ('CAPEX','OMR 6 million'),('Annual OPEX','OMR 1500000/year'),('Selling price','OMR 50/t'),
        ('Discount rate','9%')]

def document(ext):
    buf=io.BytesIO()
    if ext=='pdf':
        from reportlab.pdfgen.canvas import Canvas
        c=Canvas(buf)
        for i,(key,val) in enumerate(SAMPLE):c.drawString(40,780-i*25,key+': '+val)
        c.save()
    elif ext=='xlsx':
        import openpyxl
        wb=openpyxl.Workbook()
        wb.active.title='Plant'
        for row in SAMPLE:wb.active.append(row)
        wb.active['B7']=.85;wb.active['B7'].number_format='0%'
        wb.save(buf)
    elif ext=='docx':
        with zipfile.ZipFile(buf,'w') as z:
            rows=''.join('<w:tr>'+''.join('<w:tc><w:p><w:r><w:t>'+v+'</w:t></w:r></w:p></w:tc>' for v in r)+'</w:tr>' for r in SAMPLE)
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:tbl>'+rows+'</w:tbl></w:body></w:document>')
    else:
        return '\n'.join((k+',"'+v+'"') if ext=='csv' else k+': '+v for k,v in SAMPLE).encode()
    return buf.getvalue()

@pytest.mark.parametrize('ext',['pdf','docx','xlsx','csv','txt'])
def test_documents(ext):
    rows,warnings=extract(document(ext),ext)
    data=candidates(rows)
    assert not warnings
    values={k:normalize(k,r[0]['raw'],'tonne') for k,r in data.items()}
    assert len(values)==17
    assert values['capacity']==50000 and values['utilization']==.85
    assert values['energy']==75 and values['capex']==6e6 and values['opex']==1.5e6
    assert values['price']==50 and values['discount']==.09
    assert all(r[0]['source'] for r in data.values())

def test_untrusted_and_partial():
    hits=candidates([('row 1','Product: Glass'),('row 2','Capacity: 100 kg/year'),('row 3','Capacity: 50 kg/year')],
       lambda *a,**kw:json.dumps({'items':[dict(field='price',line=0,value='OMR 50/kg')]}))
    assert len(hits['capacity'])==2 and 'price' not in hits and 'hours' not in hits
    for k,v in [('hours','9000'),('utilization','101%'),('price','EUR 2/kg'),('capacity','2 t/day'),('years','-1')]:
        with pytest.raises(ValueError):normalize(k,v,'tonne')
    assert normalize('price','USD 1/kg','tonne')==pytest.approx(384.5)
    for ext in ['pdf','docx','xlsx','exe']:
        with pytest.raises(ValueError):extract(b'bad',ext)

def test_totals_and_locked():
    base={**fixture(),'land_capital':0,'engineering':0,'waste':0}
    data={k:dict(value=v,basis='screen') for k,v in base.items()}
    targets={'capex':dict(value=1100,basis='file'),'opex':dict(value=350,basis='file')}
    new=align(data,targets,{'labor'})
    assert [s['total'] for s in cost_breakdown(new)]==pytest.approx([1100,350])
    assert new['labor']==data['labor'] and data['equipment']['value']==1000
    with pytest.raises(ValueError):align(data,targets,{'equipment'})

def test_review_and_transfer(monkeypatch):
    from streamlit.testing.v1 import AppTest
    from process_design import design_context,design_package,seed,rank
    import research
    monkeypatch.setattr(research,'collect',lambda *a,**kw:([],[]))
    monkeypatch.setattr(research,'trade_report_excerpts',lambda *a:[])
    app=AppTest.from_file('app.py',default_timeout=30).run()
    def button(label):return next(b for b in app.button if b.label==label)
    app.radio(key='definition_start').set_value('Upload a Project File').run()
    app.file_uploader[0].set_value(('project.pdf',document('pdf'),'application/pdf')).run()
    assert button('Apply reviewed inputs').disabled
    for c in app.checkbox:c.check()
    app.run()
    button('Apply reviewed inputs').click().run()
    assert not app.exception
    button('Approve and continue').click().run()
    s=app.session_state
    d=s['project_definition']
    assert d['approved_inputs']['hours']['value']==8000
    assert 'Page 1' in d['approved_inputs']['hours']['basis']
    ctx=design_context(d,{},'Sohar')
    assert ctx['routes']==['Vacuum extrusion'] and 'Roll crusher' in ctx['specification']
    route=design_package(ctx,{k:v[0] for k,v in rank(seed(ctx),ctx).items()},{},'Screening')
    s['step']=4;s['site']='Sohar';s['route']='test';s['done']={'engineering':{'selected_route':route}}
    app.run()
    assert not app.exception
    assert button('Approve assumptions & continue').disabled
    for c in app.checkbox:
        if c.label.startswith(('Use ','I approve','Approve reviewed')):c.check()
    app.run()
    for c in app.checkbox:
        if c.label.startswith('Approve reviewed'):c.check()
    app.run()
    assert not app.exception
    assert not button('Approve assumptions & continue').disabled,[e.value for e in app.error]
    button('Approve assumptions & continue').click().run()
    assert not app.exception and s['step']==5
    from economics import calculate
    a=s['a'];m,_=calculate(a)
    assert a['price']==50 and a['energy']==75 and a['discount']==.09
    assert m['TCI (OMR)']==pytest.approx(6000000)
    assert m['Annual fixed OPEX (OMR)']+m['Annual variable OPEX (OMR)']==pytest.approx(1500000)
    assert m['Annual revenue (OMR)']==2125000
    button('Continue to market optimization').click().run()
    button('Continue with approved economic baseline').click().run()
    assert not app.exception and s['step']==7
    next(x for x in app.slider if x.label.startswith('CAPEX change')).set_value(20.).run()
    assert s['a']==a and not app.exception

def test_partial_preserved_and_switch(monkeypatch,tmp_path):
    import research,cache_store,cloud_ai
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(cache_store,'DB',tmp_path/'test.db')
    calls=[]
    def collect(project,extra):
        calls.append(extra)
        return [dict(title='Foamed glass',url='https://example.org/works',kind='fixture',
                     text='Foamed glass production capacity is 23,900 tonnes per year. Scheduled operation is 7,920 hours per year. Plant life is 22 years.')],[]
    monkeypatch.setattr(research,'collect',collect)
    def model(prompt,json_mode):
        return json.dumps(dict(product='Foamed glass',sector='Materials',unit='tonne',
            hours=dict(value=7920,unit='hours/year',basis='Plant study',passage_id=1),
            years=dict(value=22,unit='years',basis='Plant study',passage_id=1)))
    monkeypatch.setattr(cloud_ai,'complete',model)
    app=AppTest.from_file('app.py',default_timeout=25).run()
    app.radio(key='definition_start').set_value('Upload a Project File').run()
    app.file_uploader[0].set_value(('partial.txt',b'Project: Foamed glass production\nCapacity: 9500 t/year\nSector: Glass','text/plain')).run()
    next(b for b in app.button if b.label=='Apply reviewed inputs').click().run()
    assert not app.exception and calls
    s=app.session_state
    assert s['definition_capacity']==9500 and s['definition_sector']=='Glass'
    assert s['definition_hours']==7920 and s['definition_years']==22
    count=len(calls);app.run()
    assert len(calls)==count
    app.radio(key='definition_start').set_value('Start a New Project').run()
    assert not app.exception and s['definition_name']=='' and not s['definition_capacity']
    assert 'document_review' not in s
