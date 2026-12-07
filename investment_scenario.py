"""Source-anchored screening assumptions for compatible process configurations."""
from engineering_assessment import IEA, profile_for
from investment_preview import CBO, installed_benchmarks

BRICK_EQUIPMENT = 'https://innojs.ltu.bg/index.php/scjournal-inno/article/download/395/758#page=12'
FACTORS = 'https://pselab.chem.polimi.it/wp-content/uploads/2023/02/L7A-Plant-Economics.pdf#page=8'
CLAY = 'https://pubs.usgs.gov/periodicals/mcs2025/mcs2025.pdf#page=64'
GAS = 'https://www.mcd.om/en/Default/Home/GetDocumentById/w2o43c1p0o68XOjuNGmomw#page=140'
TRADE = 'https://wits.worldbank.org/trade/comtrade/en/country/OMN/year/2024/tradeflow'
WATER = 'https://dhofarservices.nama.om/en-us/Pages/Water-Tariff.aspx'
FX = 'https://cbo.gov.om/Pages/DFESearch.aspx'
H2 = 'https://www.iea.org/reports/global-hydrogen-review-2023/production'
USD_PER_OMR = 2.6008
EUR_OMR = .45


def preliminary_scenario(product, route, site, unit, basis, references, location):
    """Return a coherent package and explicit provisional assumptions, or no model."""
    profile = profile_for(product)
    tonnes_per_unit = {'tonne':1,'tonnes':1,'t':1,'kg':.001}.get(unit.strip().casefold())
    capacity = basis.get('capacity',{}).get('value',0)
    utilization = basis.get('utilization',{}).get('value',0)
    if not profile or not tonnes_per_unit or not capacity or not utilization or route.get('site')!=site:
        return {}
    if 'energy' not in basis:
        return {}
    capacity_t = capacity * tonnes_per_unit
    output = capacity * utilization
    result = {}
    def put(key, value, note, links=(), *, status='Hypothetical screening assumption'):
        result[key] = {'value':value,'basis':note,'status':status,'links':list(links)}
    def estimate(key, value, note, links):
        put(key,value,note,links,status='Engineering estimate — calculated screening value')
    def inactive(key,note):
        put(key,0.,note,status='Hypothetical screening assumption — explicitly not applicable')

    packages = installed_benchmarks(product,route,capacity,unit)
    if profile in ('hydrogen','ammonia'):
        if len(packages)!=(2 if profile=='ammonia' else 1):
            return {}
        capex = sum((p['Installed CAPEX low (OMR)']+p['Installed CAPEX high (OMR)'])/2 for p in packages)
        sources = tuple(p['source'] for p in packages)+(CBO,FACTORS)
        for key, share, scope in [('equipment',.40,'bare equipment'),('installation',.23,'installation and plant electrical'),
                                  ('construction',.17,'package civil work'),('engineering',.12,'engineering and EPC services'),
                                  ('infrastructure',.08,'in-package balance of plant and connections')]:
            put(key,capex*share,f'Allocate {share:.0%} of the scaled IEA installed-package midpoint to {scope}. Allocations sum to 100% and are synthetic, not vendor splits. External power generation, long-distance pipelines and export terminals are outside this case.',sources)
        fixed = .03*capex
        for key, fraction in [('labor',.40),('maintenance',.45),('overhead',.15)]:
            put(key,fixed*fraction,f'Allocate {fraction:.0%} of IEA fixed OPEX (3% of package CAPEX) to {key}; retained inside the common fixed-OPEX envelope.',sources)
        water_intensity = (0.18 if profile=='ammonia' else 1)*18.015/2.016/.75 * tonnes_per_unit
        if 'water' not in basis:
            estimate('water',water_intensity,'Electrolysis stoichiometric requirement divided by assumed 75% process-water recovery. Cooling and offsites require separate sizing.',sources)
        for key, why in [('raw','Water is charged under utilities; air nitrogen is separated onsite.'),
                         ('gas','Selected renewable electrolysis route is screened without purchased natural gas.'),
                         ('gas_price','No natural gas purchase in this screening route.')]:
            inactive(key,why)
        if profile=='ammonia':
            estimate('price',109918380/346997*tonnes_per_unit/USD_PER_OMR,
                     '2024 Oman anhydrous ammonia export unit value converted to OMR. No green premium assumed. Adjust for actual sales terms.',
                     [TRADE+'/Exports/partner/ALL/product/281410',CBO])
        else:
            put('price',4*1000*tonnes_per_unit/USD_PER_OMR,'USD 4/kg scenario at the high end of an IEA 2030 production-cost range. A cost-based price proxy, with no signed offtake or market sale implied.',[H2,CBO])
    else:
        tech=route.get('stage_technologies',{})
        if (tech.get('Forming'),tech.get('Drying'),tech.get('Firing')) != (
                'Vacuum extrusion','Kiln-heat recovery dryer','Continuous tunnel kiln'):
            return {}
        ratio=capacity_t/103500
        if not .15<=ratio<=3:
            return {}
        equipment=4250000*EUR_OMR*ratio**.65
        estimate('equipment',equipment,'Midpoints of the 2026 small-to-medium brick equipment and capacity bands (€4.25m and 103,500 t/y), scaled with an assumed 0.65 exponent and €1 = OMR 0.45 screening FX. Same publication-year basis; no unsupported geographic multiplier.',[BRICK_EQUIPMENT,FX])
        for key,fraction in [('installation',.35),('construction',.38),('engineering',.24),('infrastructure',.35)]:
            put(key,equipment*fraction,f'{fraction:.0%} of bare equipment for {key}, using a conceptual factorial split guided by published cost classes. Excludes equipment purchase, leased land and contingency.',[FACTORS,BRICK_EQUIPMENT])
        put('labor',max(12,round(24*(capacity_t/24000)**.55))*7200,'Assumed 24 FTE at 24,000 t/y scaled sublinearly, minimum 12; OMR 7,200/FTE/year loaded payroll. Confirm shift plan and Oman wages.')
        put('maintenance',equipment*.04,'Four percent of bare equipment annually, an assumed reserve separate from payroll.',[FACTORS])
        put('overhead',result['labor']['value']*.25,'25% of production payroll for administrative and site support, excluding payroll and maintenance.')
        put('raw',18/USD_PER_OMR/.85*tonnes_per_unit,'USGS 2024 common clay ex-works benchmark, USD 18/t ÷ assumed 85% dry-feed yield. Inbound freight accounted under logistics.',[CLAY,CBO])
        if 'water' not in basis:
            put('water',.15/.85*tonnes_per_unit,'Assumed 0.15 m³ of net added forming water per tonne of dry clay and 85% dry-feed yield.')
        if 'gas' not in basis:
            put('gas',3/.036*tonnes_per_unit,'Engineering 3 GJ/t combined kiln-and-dryer duty ÷ indicative 0.036 GJ/standard m³ gas LHV.',[GAS])
        estimate('gas_price',4.18/USD_PER_OMR*.036/1.05505585,
                 'Oman industrial producer reported USD 4.18/MMBtu, 2023–July 2025. Converted using scenario gas LHV. Site tariff is contractual.',[GAS,CBO])
        put('price',446030/1381000/USD_PER_OMR*1000/3*tonnes_per_unit,
            '2024 Oman building-brick import unit value converted using assumed 3 kg per brick. Import parity screening proxy; delivered and factory-gate terms differ.',
            [TRADE+'/Imports/partner/ALL/product/690410',BRICK_EQUIPMENT,CBO])
    schedule=next((ref for ref in references if ref.get('electricity_flat_tariff')),None)
    if not schedule and 'tariff' not in basis:
        return {}
    if schedule and 'tariff' not in basis:
        voltage='11 kV' if profile=='brick' else '132–400 kV'
        put('tariff',schedule['electricity_flat_tariff'][voltage],
            f'Nama Supply Option 3 electricity scenario at assumed {voltage}. Contract, service-area eligibility and renewable power procurement require confirmation.',[schedule['url']])
    if 'water_price' not in basis:
        put('water_price',1.32,'Nama Dhofar 2025 non-residential water tariff comparator. Utility-grade water pricing may differ.',[WATER])
    inactive('land_capital','Leased serviced plot screening convention; land rent is charged annually. No land acquisition assumed.')
    land_rate=location.get('economic_parameters',{}).get('land_rate',{})
    if 'land' not in basis:
        rate=land_rate.get('value') or 1
        area=capacity_t*(.4 if profile=='brick' else 2)
        put('land',area*rate,f'Assumed {area:,.0f} m² industrial plot × OMR {rate:g}/m²/year. Published site rate where available; otherwise Madayn OMR 1/m²/year proxy. Excludes separately procured renewable-generation land.',
            land_rate.get('links') or ['https://madayn.om/sur-industrial-city/'])
    put('contingency',.15,'15% conceptual contingency on approved direct capital and duty, before VAT.',[FACTORS])
    for key,value,note in [
        ('import_share',.65,'65% of estimated bare equipment value assumed imported.'),
        ('customs',.05,'5% standard-duty scenario subject to tariff classification, origin and any approved exemption.'),
        ('vat_recovery',1.,'Assumed fully recoverable input VAT for a registered business making taxable supplies. Cash timing is outside this model.'),
        ('debt_share',.60,'60% debt and 40% equity capital structure scenario.'),
        ('loan_years',min(10,basis.get('years',{}).get('value',10)),'Ten-year indicative loan capped at project life.'),
        ('discount',.09,'9% project discount-rate scenario. No project-specific WACC is assumed evidenced.'),
        ('tax_holiday',0.,'No tax holiday credited pending written eligibility.'),
        ('byproduct',0.,'No by-product revenue credited without an offtake, recovery and handling design.'),
    ]:
        put(key,value,note)
    lending=next((ref for ref in references if ref.get('lending_benchmark')),None)
    if lending:
        put('interest',lending['lending_benchmark']['rate'],lending['condition'],[lending['url']])
    put('logistics',(3.8 if profile=='brick' else 2.)*tonnes_per_unit,'Screening allowance per tonne for local handling and trucking. Excludes international shipping and dedicated export infrastructure.')
    put('other',(1.8 if profile=='brick' else 2.5)*tonnes_per_unit,'Conceptual consumables and routine variable operating allowance. Utilities, logistics, waste and feedstock are separate.')
    put('waste',(0.6 if profile=='brick' else 0.8)*tonnes_per_unit,'Conceptual allowance for handling and disposal. Confirm waste classification and contractor price.')
    mixed={**result,**basis}
    if result:  # Keep the baseline capital and fixed-cost model internally consistent.
        for key in ('equipment','installation','construction','engineering','infrastructure','labor','maintenance','overhead'):
            mixed[key]=result[key]
    annual_unit=sum(mixed[k]['value'] for k in ('raw','logistics','other','waste'))
    annual_unit+=sum(mixed[q]['value']*mixed[p]['value'] for q,p in
                     [('energy','tariff'),('water','water_price'),('gas','gas_price')])
    annual_fixed=sum(mixed[key]['value'] for key in ('labor','maintenance','land','overhead'))
    estimate('working_capital',(output*annual_unit+annual_fixed)/12,
             'One month of modeled cash OPEX as provisional operating reserve; requires an inventory and credit-cycle study.',[FACTORS])
    return result
