"""Process synthesis and screening. Unit operations can be reused across product families."""
import json
import math
import re
from math import ceil
from engineering_assessment import stage_options, sizing, profile_for

# Relative screening classes: energy, installed complexity, service effort,
# scale flexibility, quality control, resource demand, emission control burden.
# 1 low, 2 moderate, 3 high. These are engineering judgments, not observations.
def concept(name, equipment, inputs, quality, impact, classes, mode='continuous'):
    return dict(name=name,equipment=equipment,resource=inputs,quality=quality,impact=impact,
                classes=classes,scale=mode,trl='Industrial design candidate',sources=[])


OPERATIONS = {
    'Resin preparation': [
        concept('Gravimetric feeding','Loss-in-weight feeder','Resin pellets and electricity','Stable mass flow','Contain pellet spills','1213321'),
        concept('Volumetric feeding','Screw feeder','Resin pellets and electricity','Check bulk density','Collect spilled pellets','1112211')],
    'Web forming': [
        concept('Blown film extrusion','Extruder, annular die and air ring','Electricity and cooling air','Control bubble stability and gauge','Recover edge trim and ventilate melt zone','2223222'),
        concept('Cast film extrusion','Flat die extruder and chill rolls','Electricity and cooling water','Uniform web gauge and clarity','Recirculate cooling water and trim','2323322')],
    'Roll finishing': [
        concept('Surface winding','Driven surface winder','Roll cores and electricity','Check roll tension','Guard nip points','1113211'),
        concept('Centre winding','Torque-controlled rewinder','Roll cores and electricity','Control web stretch','Guard rotating shafts','1212311')],
    'Crushing': [
        concept('Jaw crushing','Jaw crusher and feeder','Motor and wear plates','Coarse feed reduction','Enclose dust and isolate vibration','2213212'),
        concept('Impact crushing','Impact crusher and screen','Rotor power and liners','More fines and tighter top size','Capture fine dust and recycle oversize','3233323')],
    'Grinding': [
        concept('Ball milling','Ball mill with drive','Electricity and grinding media','Broad fine size range with classification','Manage media wear and dust','3223222'),
        concept('Vertical roller milling','Roller mill and fan','Electricity and roller maintenance','Adjustable grind with controlled feed','Capture entrained fines','2323322')],
    'Classification': [
        concept('Dynamic air classification','Rotor classifier and collector','Fan power and dry air','Adjustable fine cut size','Contain airborne fines','2223332'),
        concept('Static air classification','Static separator and cyclone','Airflow and fan drive','Coarser cut with wider distribution','Recover dust at vent','1113212')],
    'Powder recovery': [
        concept('Pulse-jet filtration','Baghouse and rotary valve','Compressed air and filter bags','High capture of fine particles','Monitor bag leaks and dust disposal','2223321'),
        concept('Cartridge filtration','Cartridge collector and hopper','Replacement cartridges and air','Fine capture at limited dust loading','Control dust during cartridge change','1122322','modular')],
    'Billet heating': [
        concept('Induction heating','Induction coil and power supply','Electricity and cooling','Precise billet temperature control','Grid emissions and cooling duty','2313321'),
        concept('Gas furnace heating','Billet furnace and burner','Fuel and combustion air','Check radial temperature gradients','Flue gas and NOx controls','3223223')],
    'Metal forming': [
        concept('Direct extrusion','Hydraulic press and tooling','Hydraulic power and dies','Wide profile range with die control','Recycle butt ends and trim','2323322'),
        concept('Indirect extrusion','Hollow stem press and tooling','Hydraulics and specialized dies','Lower friction with profile constraints','Recover billet ends','1332222')],
    'Quenching': [
        concept('Forced-air quenching','Fan bank and runout table','Fan electricity','Limits distortion for suitable alloys','Noise and waste heat','1113211'),
        concept('Water spray quenching','Spray bank and recirculation loop','Cooling water and pumps','Higher cooling rate for demanding alloys','Treat blowdown and mist','2223332')],
    'Straightening and cutting': [
        concept('Stretch straightening and sawing','Stretcher and cut-off saw','Hydraulics and blades','Length and straightness control','Recover chips and trim','1223322')],
    'Age hardening': [
        concept('Batch artificial ageing','Recirculating ageing oven','Heat and fans','Temper control by lot','Heat losses during loading','2212322','batch'),
        concept('Continuous artificial ageing','Conveyor ageing furnace','Continuous heat supply','Consistent hold at steady throughput','Recover exhaust heat','2323322')],
    'Water purification': [
        concept('Reverse osmosis and electrodeionization','RO skid and polishing stack','Feed water and electricity','Low ionic carryover','Manage reject water','2313322','modular'),
        concept('Reverse osmosis and ion exchange','RO skid and resin beds','Water and regenerant','Monitor ion breakthrough','Treat spent regenerant','1223333','modular')],
    'Mixing': [
        concept('Pug milling','Pug mill and metered feed','Motor power and controlled moisture','Homogeneous plastic feed','Contain fines at charging','2223322'),
        concept('Pan mixing','Pan mixer and dosing hopper','Motor and wear parts','Flexible lot formulation','Dust at batch discharge','1222222','batch')],
    'Cooling': [
        concept('Countercurrent air cooling','Cooling section and fans','Forced air','Control thermal gradients','Return hot air to dryer when compatible','1213321')],
    'Cleaning': [
        concept('Air and screen separation','Aspirator and sieve','Fan electricity','Remove light and oversize impurities','Contain screenings and dust','1113212'),
        concept('Optical sorting','Sorter and ejector bank','Electricity and compressed air','Reject color defects','Separate rejected solids','2322331','modular')],
    'Oil extraction': [
        concept('Screw pressing','Expeller and cake discharge','Electricity and screw wear','Continuous extraction with frictional heat','Recover press cake','2223222'),
        concept('Hydraulic pressing','Hydraulic press and baskets','Hydraulic power and press cloth','Low shear and lot control','Collect cake and wash water','1211322','batch')],
    'Clarification': [
        concept('Plate filtration','Plate filter press and pump','Filter cloth and pressure','Control suspended solids','Collect filter cake','1222322','batch'),
        concept('Centrifugal clarification','Disc-stack centrifuge','Electricity and rotating maintenance','Continuous solids removal','Manage sludge and noise','2333222')],
    'Packaging': [
        concept('Gravimetric filling','Weigh filler and sealer','Electricity and packaging','Mass control across density changes','Minimize overfill and packaging waste','1213321'),
        concept('Volumetric filling','Metering filler and sealer','Power and containers','Verify fill against bulk density','Recover spills and off-spec fills','1113212')],
}

WEIGHTS={'Maturity':20,'Energy efficiency':15,'Capital cost':12,'Operating cost':12,
         'Scale fit':12,'Product quality':14,'Resources':8,'Environment':7}
BANDS={1:'Low',2:'Moderate',3:'High'}
# Apply the same physical screening rubric to the existing published profile data.
LEGACY={
    'Alkaline electrolysis':('Alkaline stack and gas separator','2223222','Gas purity needs crossover control'),
    'PEM electrolysis':('PEM stack and rectifier','2323332','High purity with flexible load'),
    'Solid oxide electrolysis':('Solid oxide stack and steam supply','1332232','Check thermal cycling and degradation'),
    'AEM electrolysis':('AEM stack and balance of plant','2232222','Demonstrate stack stability'),
    'Cryogenic air separation':('Cold box and air compressor','3323332','High nitrogen purity'),
    'Pressure swing adsorption':('Adsorber beds and compressor','2222222','Validate oxygen slip at turndown'),
    'Haber–Bosch loop':('Synthesis reactor, compressor and condenser','3333332','Control purge and product water'),
    'Vacuum extrusion':('Vacuum extruder and cutter','2223322','Consistent shape and low entrained air'),
    'Dry pressing':('Die press and powder feeder','2322322','Check green strength and tolerances'),
    'Kiln-heat recovery dryer':('Heat recovery duct and dryer','1323321','Control moisture gradients'),
    'Separately heated dryer':('Dryer and burner','3232323','Independent moisture control'),
    'Continuous tunnel kiln':('Tunnel kiln and kiln cars','2323322','Stable firing profile'),
    'Periodic kiln':('Batch kiln and burner','3231323','Flexible firing curve by batch'),
}


def standard_stages(profile):
    stages={}
    for stage,options in stage_options(profile).items():
        stages[stage]=[]
        for o in options:
            equipment,classes,quality=LEGACY[o['name']]
            stages[stage].append(dict(o,equipment=equipment,classes=classes,quality=quality))
    return stages


def inherited_specification(definition):
    parts=[definition.get('product',''),definition.get('specification',''),definition.get('overview','')]
    return ' · '.join(dict.fromkeys(str(x).strip() for x in parts if x and str(x).strip()))


def design_context(definition,market,site,specification=''):
    values=definition['approved_inputs']
    return dict(project=definition['name'],product=definition['product'],sector=definition.get('sector',''),
                feed=definition.get('feedstock',[]),routes=definition.get('routes',[]),site=site,
                market=market,specification=specification or inherited_specification(definition),
                capacity=values['capacity']['value'],hours=values['hours']['value'],
                utilization=values['utilization']['value'],unit=definition['unit'])


def seed(ctx):
    """Infer duties from the requested transformation. Never guess an unfamiliar conversion."""
    name=' '.join([ctx['project'],ctx['product'],*ctx['routes']]).lower()
    spec=(ctx['specification']+' '+str(ctx['market'].get('scope',''))).lower()
    profile=profile_for(ctx['product']) or profile_for(ctx['project'])
    if profile:
        core=standard_stages(profile)
        if profile=='brick':
            stages={'Crushing':OPERATIONS['Crushing'],'Mixing':OPERATIONS['Mixing'],**core,'Cooling':OPERATIONS['Cooling']}
        else:
            stages={'Water purification':OPERATIONS['Water purification'],**core}
    elif (re.search(r'\b(films?|sheeting|flexible packaging)\b',name)
          and re.search(r'plastic|polymer|polyethylene|polypropylene|thermoplastic|ldpe|hdpe|l(l)?dpe',name+' '+' '.join(ctx['feed']).lower())
          and not re.search(r'laminat|biaxial|coated|thermoset',name+' '+spec)):
        stages={stage:OPERATIONS[stage] for stage in ('Resin preparation','Web forming','Roll finishing')}
        if re.search(r'\b(blown|cast)\b',name+' '+spec):
            stages['Web forming']=[o for o in stages['Web forming'] if o['name'].split()[0].lower() in (name+' '+spec).split()]
    elif re.search(r'extru',name) and re.search(r'alumini?um|copper|metal|billet|brass',name):
        stages={s:OPERATIONS[s] for s in ('Billet heating','Metal forming','Quenching','Straightening and cutting')}
        if re.search(r'\bt[56]\b|artificial ag|age hardened',spec):
            stages['Age hardening']=OPERATIONS['Age hardening']
    elif re.search(r'press(?:ed|ing)|expeller',name) and 'oil' in name:
        stages={s:OPERATIONS[s] for s in ('Cleaning','Oil extraction','Clarification')}
    elif re.search(r'\b(?:ground|grind\w*|mill\w*|pulveri[sz]\w*|microni[sz]\w*)\b',name) and 'wet grinding' not in name:
        stages={}
        if re.search('rock|stone|ore|marble|lump|quarry',name+' '+' '.join(ctx['feed']).lower()):
            stages['Crushing']=OPERATIONS['Crushing']
        for s in ('Grinding','Classification','Powder recovery'):
            stages[s]=OPERATIONS[s]
    else:
        return {}
    if re.search(r'\b(?:bagged|sacks|bottled|packaged)\b',spec):
        stages['Packaging']=OPERATIONS['Packaging']
    return stages


def metrics(option,ctx):
    energy,cap,service,scale,quality,resource,impact=map(int,option['classes'])
    trl=str(option['trl'])
    maturity=9 if trl.startswith('9') or trl.startswith('Commercial') else 5 if trl.startswith(('6','7','8')) else 6
    from design_units import canonical_unit
    mass={'kg':.001,'kt':1000,'tonne':1}.get(canonical_unit(ctx['unit']))
    high_volume=bool(mass and ctx['capacity']/ctx['hours']*mass>=5)
    precision=bool(re.search(r'purity|tolerance|precision|micron|grade|fine|export|d9[057]',str(ctx['market'])+ctx['specification'],re.I))
    scale_fit=(3+scale*2 if high_volume else 8 if scale==2 else 7)
    if high_volume and scale==1:
        scale_fit=2
    if option['name']=='Pressure swing adsorption' and high_volume:
        # Train count and purity risk for a large synthesis loop.
        scale_fit=3
        quality=1
        precision=True
    ratings=[maturity,12-energy*3,12-cap*3,12-1.5*(service+energy),scale_fit,
             max(2,9-(3-quality)*(3 if precision else 2)),12-resource*3,12-impact*3]
    return dict(zip(WEIGHTS,ratings))


def score(option,ctx):
    return round(sum(v*WEIGHTS[k] for k,v in metrics(option,ctx).items())/100,2)


def matrix(option,ctx):
    energy,cap,service,scale,quality,resource,impact=map(int,option['classes'])
    intensity=option.get('intensity')
    cost=option.get('cost')
    row={'Technology':option['name'],'Score / 10':score(option,ctx),
            'Maturity':option['trl'],'Energy efficiency':f'{intensity[0]}–{intensity[1]} kWh/kg H₂' if intensity else BANDS[energy]+' energy demand',
            'Capital cost':f'USD {cost[0]:,}–{cost[1]:,}/kW' if cost else BANDS[cap]+' equipment complexity',
            'Operating cost':BANDS[ceil((energy+service)/2)]+' power and service burden',
            'Scalability':option['scale'],'Product quality':option['quality'],
            'Resources':option['resource'],'Environmental impact':option['impact']}

    for field,obs in option.get('observations',{}).items():
        row[field]=f"{obs['value']:,.4g} {obs['unit']} · comparator"
    return row


def rank(stages,ctx):
    from engineering_screen import feasible,preferred
    groups=feasible(stages,ctx)
    best=preferred(groups,ctx)
    def priority(stage,o):
        if o not in groups.get(stage,[]):
            return (False,False,False,0)
        return (True,o==best[stage],metrics(o,ctx)['Maturity']>=9,score(o,ctx))
    return {stage:sorted(opts,key=lambda o:priority(stage,o),reverse=True)
            for stage,opts in stages.items()}


def diagram(ctx,selected):
    """Draw only chosen operations. Use separate feeds for parallel production."""
    q=lambda x:json.dumps(str(x),ensure_ascii=False)
    dot=['digraph Process {','graph [rankdir=TB,bgcolor="transparent",nodesep=.32,ranksep=.44,pad=.2]',
         'node [shape=box,style="rounded,filled",fontname="Helvetica",fontsize=11,margin=".18,.12",color="#97b7bf",fillcolor="#edf6f7",fontcolor="#123347"]',
         'edge [color="#477785",arrowsize=.68,fontsize=10,fontname="Helvetica",fontcolor="#37707b"]']
    stages=list(selected)
    ammonia={'Electrolysis','Nitrogen separation','Ammonia synthesis'}<=set(stages)
    feed='Water' if 'Electrolysis' in stages else ', '.join(ctx['feed']) or 'Incoming material'
    dot.append(f'feed [label={q(feed)},shape=oval,fillcolor="#d9f4e7"]')
    previous='feed'
    nodes={}
    for i,(stage,option) in enumerate(selected.items(),1):
        key=f's{i}'
        nodes[stage]=key
        label=f'{i:02d}   {stage}\n{option["name"]}'
        dot.append(f'{key} [label={q(label)}]')
        if ammonia and stage=='Nitrogen separation':
            dot.extend(['air [label="Air",shape=oval,fillcolor="#d9f4e7"]',f'air -> {key}'])
            continue
        if ammonia and stage=='Ammonia synthesis':
            dot.extend([f'{previous} -> {key} [label="Hydrogen"]',
                        f'{nodes["Nitrogen separation"]} -> {key} [label="Nitrogen"]'])
        else:
            dot.append(f'{previous} -> {key}')
        if stage=='Electrolysis':
            dot.extend(['oxygen [label="Oxygen coproduct",fillcolor="#fff1d4"]',f'{key} -> oxygen [style=dashed]'])
        previous=key
    if 'Classification' in nodes and 'Grinding' in nodes:
        dot.append(f'{nodes["Classification"]} -> {nodes["Grinding"]} [label="Oversize",style=dashed,constraint=false]')
    if 'Firing' in nodes and selected.get('Drying',{}).get('name')=='Kiln-heat recovery dryer':
        dot.append(f'{nodes["Firing"]} -> {nodes["Drying"]} [label="Recovered heat",style=dashed,constraint=false]')
    output=f'{ctx["product"]}\n{ctx["capacity"]:,.2f} {ctx["unit"]}/year'
    dot.extend([f'product [label={q(output)},fillcolor="#123e54",fontcolor="white"]',f'{previous} -> product','}'])
    return dot[0]+'\n'+';\n'.join(dot[1:-1])+';\n'+dot[-1]


def design_package(ctx,selected,params,justification):
    from investment_preview import installed_benchmarks
    profile=profile_for(ctx['product']) or profile_for(ctx['project'])
    unit,capacity,hours=ctx['unit'],ctx['capacity'],ctx['hours']
    rate=capacity/hours
    annual=capacity*ctx['utilization']
    quantities,transfer=[],{}
    if profile and all(k in selected and selected[k]['name'] in [o['name'] for o in v]
                       for k,v in stage_options(profile).items()):
        quantities,transfer=sizing(profile,selected,capacity,unit,hours,ctx['utilization'],
                                  params.get('storage'),ctx['site'],params)
    unresolved=[q['quantity']+' · '+q['basis'] for q in quantities if q['value'] is None]
    if not quantities:
        unresolved.append('No compatible whole-process reference balance. Confirm machine loads, yield and stage duties before costing.')
    quantities=[q for q in quantities if q['value'] is not None]
    def add(name,value,units,reason):
        quantities.append(dict(quantity=name,value=value,unit=units,basis=reason,links=[]))
    if not quantities:
        add('Saleable output',annual,unit+'/year','Annual nameplate × utilization once')
        add('Equipment design throughput',rate,unit+'/h','Annual nameplate ÷ scheduled hours')
        if params.get('storage'):
            add('Product storage inventory',rate*params['storage'],unit,'Design output × buffer hours')
    if params.get('yield'):
        add('Main feed design rate',rate/params['yield'],unit+'/h','Nameplate rate ÷ entered saleable yield, same unit basis')
    equipment_basis=[]
    for stage,option in selected.items():
        data=params.get('packages',{}).get(stage,{})
        duty=data.get('duty') or rate
        rating=data.get('rating')
        count=ceil(duty/rating) if rating else 1
        equipment_basis.append(dict(stage=stage,equipment=option['equipment'],count=count,
            basis=(f'{duty:,.3f} {unit}/h ÷ {rating:,.3f} per machine, rounded up' if rating else
                   'One functional package. Confirm parallel units with supplier.'),
            **({'power':count*data['power']} if data.get('power') is not None else {}),
            **({'price':count*data['price']} if data.get('price') else {})))
    for field,target,units in [('price','equipment','OMR'),('power','energy','kWh/'+unit)]:
        if equipment_basis and all(field in r for r in equipment_basis) and params.get('complete_'+field):
            total=sum(r[field] for r in equipment_basis)
            value=total if field=='price' else total/rate
            note=('Sum of reviewed bare prices × unit counts.' if field=='price' else
                  f'Sum of operating electrical loads {total:g} kW ÷ {rate:g} {unit}/h, including reviewed auxiliaries.')
            transfer[target]=dict(value=value,unit=units,basis=note,status='Engineering estimate — user design data',links=[])
    # Estimate missing stage loads on a saleable mass basis. A partial schedule
    # cannot be summed as though it covered the entire line.
    intensities={'Crushing':5,'Grinding':55,'Classification':9,'Powder recovery':6,
                 'Resin preparation':12,'Web forming':550,'Roll finishing':18,'Packaging':4}
    mass={'tonne':1,'t':1,'kg':.001,'tonnes':1}.get(unit.lower())
    if mass and equipment_basis and all(row['stage'] in intensities for row in equipment_basis):
        for row in equipment_basis:
            if 'power' not in row:
                intensity=intensities[row['stage']]
                row['power']=intensity*mass*rate
                row['basis']+=f' Screening load: {intensity} kWh/t × {mass*rate:g} t/h across this duty.'
        if 'energy' not in transfer and not any(params.get('packages',{}).get(k,{}).get('power') is not None for k in selected):
            total=sum(row['power'] for row in equipment_basis)
            transfer['energy']=dict(value=total/rate,unit='kWh/'+unit,status='Engineering estimate — screening assumption',
                basis=f'Sum of stage allowances {total:g} kW ÷ {rate:g} {unit}/h. Verify vendor loads.',links=[])
        for field,value,note in [('gas',0.,'Electric drives and heaters, no fuel-fired drying assumed.'),
                                 ('water',(.35 if 'Web forming' in selected else .05)*mass,'Service and cooling makeup allowance for a dry line.')]:
            transfer.setdefault(field,dict(value=value,unit='m3/'+unit,basis=note,links=[],
                status='Engineering estimate — screening assumption' if value else 'Hypothetical screening assumption — explicitly not applicable'))
    for key,units in [('equipment','OMR'),('maintenance','OMR/year'),('energy','kWh/'+unit),
                      ('water','m³/'+unit),('gas','m³/'+unit),('other','OMR/'+unit)]:
        value=params.get(key)
        if value is not None and math.isfinite(value) and value>=0:
            transfer[key]=dict(value=value,unit=units,status='User scenario assumption',
                               basis='Engineering review: total selected line on approved scope. Supersedes component estimates.',links=[])
    for key in ('energy','water','gas'):
        if key in transfer:
            add('Selected line · '+key,transfer[key]['value']*annual,transfer[key]['unit'].split('/')[0]+'/year',
                'Selected intensity × expected saleable production. '+transfer[key]['basis'])
    table=[]
    for i,(stage,o) in enumerate(selected.items(),1):
        table.append({'No.':i,'Stage':stage,'Technology':o['name'],'Equipment':o['equipment'],
                      'Requirement':o['resource'],'Control point':o['quality']})
    choices={s:o['name'] for s,o in selected.items()}
    route=dict(name=' → '.join(choices.values()),site=ctx['site'],stage_technologies=choices,
               technology_choices=list(choices.values()),basis=justification,equipment=[o['equipment'] for o in selected.values()],
               process_blocks=list(selected),stage_table=table,quantities=quantities,engineering_transfer=transfer,
               resource_requirements=[dict(v,key=k) for k,v in transfer.items() if k in ('energy','water','gas')],
               cost_parameters={k:v for k,v in transfer.items() if k in ('equipment','maintenance','other')},
               bfd=diagram(ctx,selected),score=round(sum(score(o,ctx) for o in selected.values())/len(selected),2),context=ctx,
               limitations=unresolved,assumptions=params,selected_options=selected)
    route['stage_benchmarks']={stage:option['observations'] for stage,option in selected.items() if option.get('observations')}
    route['equipment_schedule']=equipment_basis
    route['resource_schedule']=[{'stage':s,'resources':o['resource'],'impact':o['impact']} for s,o in selected.items()]
    route['installed_packages']=installed_benchmarks(ctx['product'],route,capacity,unit)
    if route['installed_packages']:
        route['cost_parameters']['package_comparators']=route['installed_packages']
    return route
