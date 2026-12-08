"""Auditable screening models. Benchmarks retain source boundaries and original years."""
import json

IRENA = 'https://www.irena.org/-/media/Files/IRENA/Agency/Publication/2023/Jun/IRENA_Innovation_landscape_smart_electrification_2023.pdf#page=165'
MIT = 'https://ceepr.mit.edu/wp-content/uploads/2025/01/MIT-CEEPR-WP-2025-02.pdf#page=15'
IEA = 'https://www.iea.org/files/c32f2c59-38ce-40d4-a424-9b20c9d7a149/GlobalHydrogenReview2026_AssumptionsAnnex1.pdf'
BRICK = 'https://www.umweltbundesamt.at/fileadmin/site/publikationen/REP0655BFZ.pdf'
EPA = 'https://www.epa.gov/sites/default/files/2020-10/documents/c11s03.pdf'
CBO = 'https://cbo.gov.om/Pages/ExchangeRatePolicy.aspx'
ROADMAP = 'https://www.iea.org/reports/ammonia-technology-roadmap/executive-summary'
OMAN = ('https://opaz.gov.om/en/media-center/news/2022/'
        'opaz-signs-a-second-land-reservation-agreement-with-hyport-duqm-to-set-up-a-500-mw-green-hydrogen-and-ammonia-production-plant-in-duqm')


def profile_for(product):
    name = product.casefold()
    if 'brick' in name and 'clay' in name:
        return 'brick'
    if 'green' in name and 'ammonia' in name:
        return 'ammonia'
    if 'green' in name and 'hydrogen' in name:
        return 'hydrogen'
    return None


def omr_range(bounds):
    return tuple(value / 2.6008 for value in bounds)


def option(name, trl, resource, scale, impact, warning, sources, intensity=None, cost=None):
    return dict(name=name, trl=trl, resource=resource, scale=scale, impact=impact,
                warning=warning, sources=sources, intensity=intensity, cost=cost)


def stage_options(profile):
    if profile=='brick':
        return {
            'Forming': [
                option('Vacuum extrusion','9 (indicative)','Clay or shale and forming water',
                       'Continuous output','Drying removes forming water','Confirm clay plasticity and extruder throughput.',[EPA,BRICK]),
                option('Dry pressing','9 (indicative)','Granulated feed and die pressure',
                       'Verify throughput and geometry','Less forming moisture possible; added feed preparation',
                       'Confirm clay suitability, press tooling, drying demand and rejects. Extrusion balances cannot be transferred.',[EPA])],
            'Drying': [
                option('Kiln-heat recovery dryer','9 (indicative)','Kiln exhaust heat and fan electricity',
                       'Continuous','Can reduce purchased fuel','Check exhaust temperature, dust and plant turndown.',[BRICK]),
                option('Separately heated dryer','9 (indicative)','Separate heat supply and fan electricity',
                       'Separate dryer capacity limit','Extra fuel and exhaust may be required',
                       'Budget separate heat and controls. Integrated dryer and kiln fuel benchmark requires revalidation.',[EPA,BRICK])],
            'Firing': [
                option('Continuous tunnel kiln','9 (indicative)','Fuel and combustion air',
                       'Established continuous firing','Combustion emissions and dust',
                       'Confirm gas allocation, clay firing curve and emissions controls.',[EPA,BRICK]),
                option('Periodic kiln','9 (indicative)','Fuel and combustion air',
                       'Normally batch or specialized products','Repeated heat-up and cool-down',
                       'Verify batch cycles and kiln count. Fuel benchmark for continuous firing is not applicable.',[EPA])],
        }
    result = {'Electrolysis':[
        option('Alkaline electrolysis','9 (mapped)','Demineralized water; alkaline electrolyte',
               'Commercial modular trains','Renewable power and water sourcing govern impact',
               'Verify turndown, electrolyte management and renewable power profile.',[MIT,IRENA,OMAN],(50,78),(500,1000)),
        option('PEM electrolysis','9 (mapped)','Demineralized water; iridium/platinum catalysts',
               'Commercial modular trains','Critical mineral demand; flexible response',
               'Higher published capital-cost band. Verify stack procurement and compare ramping benefits against power profile.',[MIT,IRENA],(50,83),(700,1400)),
        option('Solid oxide electrolysis','7–8 (published range)','High-temperature steam and electricity',
               'Demonstration; obtain vendor guarantees','Electricity savings depend on external heat',
               'Provide high-temperature steam and confirm degradation, heat integration and commercial availability. Electrical consumption excludes steam duty.',[MIT,IRENA],(40,50)),
        option('AEM electrolysis','6 (published)','Treated water and membrane/stack supply',
               'Large prototype in cited maturity benchmark','Stack replacements and actual power mix matter',
               'Require bankable stack life, performance and availability guarantees before assuming commercial scale.',[MIT,IRENA],(57,69))]}
    if profile=='ammonia':
        result['Nitrogen separation']=[
            option('Cryogenic air separation','9 (indicative)','Air; refrigeration and compression',
                   'Suitable for large high-purity nitrogen demand','Electricity and cooling requirements',
                   'Check oxygen coproduct handling and compression duty.',[ROADMAP,IEA+'#page=7']),
            option('Pressure swing adsorption','9 (indicative)','Compressed air and adsorbent',
                   'Capacity and purity depend on train count','Check compression energy and purge losses',
                   'Confirm nitrogen purity, adsorbent and compressor capacity. Joint Haber–Bosch/ASU utility and cost benchmark cannot be applied.',[ROADMAP])]
        result['Ammonia synthesis']=[
            option('Haber–Bosch loop','9 (indicative)','Hydrogen, nitrogen, compression and heat rejection',
                   'Commercial route','Ammonia containment and renewable power matter',
                   'Confirm loop turndown and buffer storage for variable power.',[ROADMAP,IEA+'#page=7'])]
    return result


def sizing(profile, selected, capacity, unit, hours, utilization, storage_hours, site, parameters=None):
    """Use one utilization multiplier for annual totals and nameplate for equipment."""
    parameters = parameters or {}
    mass = {'tonne':1000,'tonnes':1000,'t':1000,'kg':1}.get(unit.strip().casefold())
    if not mass or not hours or not capacity or not 0 < utilization <= 1:
        return [], {}
    nameplate = capacity * mass / hours
    annual = capacity * mass * utilization
    rows, transfer = [], {}
    def add(name, value, units, basis, sources=()):
        rows.append(dict(quantity=name,value=value,unit=units,basis=basis,links=list(sources)))
    def send(key, intensity, units, basis, sources):
        transfer[key]=dict(value=intensity,unit=units,basis=basis,links=list(sources),status='Approved conceptual engineering estimate')
    add('Saleable output',annual/1000,'tonne/year','Annual nameplate × utilization.')
    add('Equipment design throughput',nameplate/1000,'tonne/h','Annual nameplate ÷ scheduled hours.')
    add('Product storage inventory',nameplate*storage_hours/1000 if storage_hours else None,'tonne',
        'Design hourly output × user-entered storage hours; excludes heel and outage margin.')
    if profile in ('hydrogen','ammonia'):
        electro=selected['Electrolysis']
        hydrogen=0.18 if profile=='ammonia' else 1
        add('Hydrogen requirement',annual*hydrogen/1000,'tonne/year','IEA input intensity 0.18 t H₂/t NH₃, or product hydrogen.',[IEA+'#page=7'] if profile=='ammonia' else [])
        if profile=='ammonia':
            nitrogen=14.007/17.031
            add('Nitrogen stoichiometric minimum',annual*nitrogen/1000,'tonne/year','N₂ + 3 H₂ → 2 NH₃; excludes purge and impurities.')
            add('Nitrogen design flow, minimum',nameplate*nitrogen/1000,'tonne/h','Nameplate NH₃ mass flow × nitrogen mass fraction.')
        add('Oxygen formed, theoretical',annual*hydrogen*15.999/2.016/1000,'tonne/year','Electrolysis mole balance. Confirm recovery and market before crediting.')
        minimum_water=hydrogen*18.015/2.016
        add('Electrolysis water, stoichiometric minimum',annual*minimum_water/1000,'m³/year','H₂O/H₂ molecular mass ratio × hydrogen, assuming water density 1,000 kg/m³. Excludes treatment and cooling losses.',[IRENA])
        recovery=parameters.get('water_recovery')
        if recovery and 0 < recovery <= 1:
            water=minimum_water/recovery
            add('Electrolysis process water intake',annual*water/1000,'m³/year','Stoichiometric water ÷ user-entered overall water recovery; excludes cooling.')
            send('water',water*mass/1000,'m³/'+unit,'Approved overall process water recovery; includes chemistry and treatment only.',[IRENA])
        else:
            add('Actual water intake',None,'m³/year',f'Obtain process-water recovery and cooling configuration for {site}; stoichiometric demand is only a lower bound.')
        kwh=sum(electro['intensity'])/2
        electric=kwh*hydrogen
        add('Electrolysis electrical design load',nameplate*electric/1000,'MW','H₂ hourly flow × midpoint of source range.',[IRENA])
        if electro['cost']:
            low, high=omr_range(electro['cost'])
            add('Electrolysis system CAPEX, low',low*nameplate*electric,'OMR','Published USD/kW × power ÷ CBO peg. Linear modular screening, original publication basis; equipment-only figure is not implied.',[IRENA,CBO])
            add('Electrolysis system CAPEX, high',high*nameplate*electric,'OMR','Same scope as low estimate. Validate unit scale and quote year before procurement.',[IRENA,CBO])
        add('Electrolysis electricity',annual*electric/1000,'MWh/year','Annual hydrogen × midpoint of published electrical intensity range.',[IRENA])
        combined=profile=='hydrogen' or selected['Nitrogen separation']['name']=='Cryogenic air separation'
        if profile=='ammonia' and combined:
            electric+=2.22/3.6
            add('Air separation and synthesis electric load',nameplate*2.22/3.6/1000,'MW','2.22 GJ/t NH₃ combined installed process benchmark.',[IEA+'#page=7'])
        if combined:
            add('Modelled electrical requirement',annual*electric/1000,'MWh/year','Includes listed unit boundaries. Excludes separately unscoped offsites and storage.',[IRENA,IEA])
            if electro['name']!='Solid oxide electrolysis':
                send('energy',electric*mass,'kWh/'+unit,'Midpoint of published electrolysis input range at approved design basis; excludes separate unscoped offsites.',[IRENA,IEA])
        add('External heating / steam',None,'GJ/year','Verify steam balance and heat integration; mandatory external steam assessment for solid oxide.')
        add('Cooling system duty',None,'MW thermal','Obtain vendor heat rejection curves, ambient design conditions and cooling method.')
        add('Compression and export conditioning',None,'MW','Specify delivery pressure, temperature and storage mode before sizing.')
    else:
        compatible=all(selected[k]['name']==v for k,v in (
            ('Forming','Vacuum extrusion'),('Drying','Kiln-heat recovery dryer'),('Firing','Continuous tunnel kiln')))
        clay_yield=parameters.get('dry_yield')
        dry=annual/clay_yield if clay_yield and 0 < clay_yield <= 1 else None
        add('Clay/shale design dry feed',nameplate/clay_yield/1000 if dry else None,'tonne/h','Nameplate ÷ user-entered saleable product per unit of dry feed.',[EPA])
        add('Clay/shale annual dry feed',dry/1000 if dry else None,'tonne/year','Saleable annual output ÷ user-entered dry feed yield.',[EPA])
        added_water=parameters.get('forming_water')
        add('Forming water',dry*added_water/1000 if dry and added_water is not None else None,'m³/year','Annual dry feed × measured net water addition (kg/kg dry feed).',[EPA])
        if dry and added_water is not None:
            send('water',mass*added_water/clay_yield/1000,'m³/'+unit,'Measured net forming water on a dry feed basis; excludes plant utility water.',[EPA])
        if compatible:
            thermal=3.0
            electrical=.3/3.6
            add('Combined drying and firing fuel energy',annual/1000*thermal,'GJ/year','Midpoint of 2.5–3.5 GJ/t for facing bricks and roof tiles. Validate the product subtype and kiln.',[BRICK])
            add('Kiln and drying thermal input',nameplate/1000*thermal/3.6,'MW thermal','Nameplate throughput × fuel benchmark ÷ 3.6.',[BRICK])
            add('Brick plant electricity',annual*electrical,'MWh/year','Midpoint of 0.1–0.5 GJ/t for bricks.',[BRICK])
            send('energy',electrical*mass,'kWh/'+unit,'Published brick-sector range midpoint; verify actual equipment and product scope.',[BRICK])
        else:
            add('Dryer and kiln thermal input',None,'MW thermal','Selected configuration is outside the integrated continuous-line benchmark; obtain equipment duties.')
        lhv=parameters.get('gas_lhv')
        gas=3.0/lhv if compatible and lhv and lhv>0 else None
        add('Natural gas volume',gas*annual/1000 if gas else None,'m³/year',f'Divide annual fuel energy by supplier LHV at agreed reference conditions. Confirm fuel for {site}.',[BRICK])
        if gas:
            send('gas',gas*mass/1000,'m³/'+unit,'Published combined fuel midpoint ÷ user-entered gas LHV in GJ/m³.',[BRICK])
        add('Cooling system duty',None,'MW thermal','Confirm cooling and waste-heat recovery design.')
    return rows, transfer


def comparison_rows(profile, stages):
    output=[]
    for stage, choices in stages.items():
        for opt in choices:
            electrical=opt['intensity']
            cost=opt['cost']
            output.append({
                'Stage':stage,'Technology':opt['name'],'TRL (1–9)':opt['trl'],
                'Efficiency / demand':f'{electrical[0]}–{electrical[1]} kWh/kg H₂' if electrical else
                    ('2.5–3.5 GJ/t fuel¹' if opt['name']=='Continuous tunnel kiln' else 'Scope-specific'),
                'CAPEX (OMR)':f'{omr_range(cost)[0]:,.0f}–{omr_range(cost)[1]:,.0f}/kW · 2023 publication' if cost else
                    (f'{omr_range((560,980))[0]:,.0f}–{omr_range((560,980))[1]:,.0f}/(t/y) · 2025²' if opt['name']=='Haber–Bosch loop' else 'Quote required'),
                'Fixed OPEX':('3% of CAPEX/year · common screening benchmark' if electrical or opt['name']=='Haber–Bosch loop' else 'Quote required'),
                'Resources':opt['resource'],'Scale':opt['scale'],'Environmental impact':opt['impact']})
    return output


def diagram(profile, selected, detailed=False):
    names=[item['name'] for item in selected.values()]
    if profile=='brick':
        names=['Clay / shale preparation',*names,'Pack and dispatch']
        if detailed:names=['Hopper and crusher',*names[1:-1],'Product cooler','Inspection and palletizer']
    else:
        names=['Water treatment',names[0],*(names[2:] if profile=='ammonia' else []),'Product storage']
        if detailed:names=['Water treatment',*names[1:-1],'Product conditioning','Product storage / export']
    nodes=[f'n{i} [label={json.dumps(name, ensure_ascii=False)}]' for i,name in enumerate(names)]
    edges=[f'n{i} -> n{i+1}' for i in range(len(names)-1)]
    if detailed and profile=='ammonia':
        nodes.append(f'nitrogen [label={json.dumps(selected["Nitrogen separation"]["name"], ensure_ascii=False)}]')
        edges.extend(['air -> nitrogen [label="Air"]','nitrogen -> n2 [label="N₂"]'])
    if detailed and profile in ('ammonia','hydrogen'):
        nodes.append('power [label="Plant-wide renewable electricity supply"]')
        edges.extend(['power -> n1 [label="Electrolyzer power"]','n1 -> oxygen [label="O₂"]'])
        if profile=='ammonia':
            edges.extend(['power -> nitrogen [label="ASU power"]','power -> n2 [label="Synthesis and compression power"]'])
            edges[1]='n1 -> n2 [label="H₂"]'
    if detailed and profile=='brick':
        edges.extend(['water -> n1 [label="Forming water"]','fuel -> n3 [label="Fuel"]'])
    return 'digraph { rankdir=TB; graph [nodesep=0.45, ranksep=0.65]; node [shape=box, style="rounded,filled", fillcolor="#eaf4fa"]; '+ '; '.join(nodes+edges)+' }'
