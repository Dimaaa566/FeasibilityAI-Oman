"""Source-linked preliminary basis for a renewable ammonia production plant."""
import re

from evidence_costs import USD_PER_OMR

OPAZ = 'https://www.opaz.gov.om/en/media-center/news/2022/signing-land-usufruct-agreement-for-first-green-hydrogen-and-ammonia-project-in-duqm'
DUQM = 'https://www.fm.gov.om/en/47729/'
HYPORT = 'https://opaz.gov.om/en/media-center/news/2022/opaz-signs-a-second-land-reservation-agreement-with-hyport-duqm-to-set-up-a-500-mw-green-hydrogen-and-ammonia-production-plant-in-duqm'
SALALAH = 'https://hydrom.om/PreviousRoundResults.aspx?cms=iQRpheuphYtJ6pyXUGiNqgnTvLaOi%2FEP'
IRENA = 'https://www.irena.org/-/media/Files/IRENA/Agency/Publication/2022/May/IRENA_Innovation_Outlook_Ammonia_2022.pdf'
FX = 'https://cbo.gov.om/Pages/FixedPeg.aspx'

CAPACITY_SOURCES = [
    {'title':'OPAZ phase-one development announcement','url':OPAZ,
     'text':'Phase one was announced at 100,000 metric tonnes of green ammonia per annum in the Special Economic Zone at Duqm.',
     'kind':'Published benchmark summary'},
    {'title':'Oman Foreign Ministry downstream phases announcement','url':DUQM,
     'text':'Each downstream phase was announced at 400,000 metric tonnes of green ammonia per year in Duqm.',
     'kind':'Published benchmark summary'},
]


def applies(project, unit):
    text=project.casefold().replace('nh₃','nh3')
    return (unit.strip().casefold() in {'t','tonne','tonnes','metric tonnes'} and
            not re.search(r'\b(?:storage only|cracking|fertilizer blending|wastewater|ammonium nitrate)\b',text) and
            bool(re.search(r'\b(?:green|renewable)\s+(?:nh3|ammonia)\b',text)))


def locations():
    from location_screen import WEIGHTS
    entries=[
        ('Special Economic Zone at Duqm', HYPORT, {
            'Feedstock':'Project precedent uses on-site electrolysis and air separation is a design option; no feedstock contract.',
            'Energy':'A separate development plans a dedicated renewables and transmission system; this project needs its own supply agreement.',
            'Water':'A published concept uses desalinated water; confirm intake, treatment and disposal allocation.',
            'Infrastructure':'Land-use agreements and an integrated chemical project are documented; shared connections are unconfirmed.',
            'Logistics':'Port of Duqm export concept is published; confirm berth and ammonia handling rights.',
            'Land':'Nearby green-ammonia land awards establish precedent; no plot assigned to this proposal.'}),
        ('Salalah Free Zone',SALALAH,{
            'Feedstock':'Hydrom lists a separate renewable hydrogen and ammonia development in Salalah.',
            'Energy':'The award provides renewable project precedent; availability for this plant is unknown.',
            'Infrastructure':'Industrial export development is planned; confirm connection scope.',
            'Logistics':'Hydrom describes export via the existing Port of Salalah; berth capacity is unconfirmed.'}),
    ]
    result=[]
    for name,url,notes in entries:
        rows={key:{'status':'Preliminary — published precedent' if key in notes else 'Unknown',
                   'score':None,'basis':notes.get(key,'Obtain project-specific written confirmation.'),
                   'quote':'','source_ids':[],'links':[url] if key in notes else []}
              for key in WEIGHTS}
        result.append({'name':name,'criteria':rows,'coverage':0,'lower':0,'upper':10,'eligible':False,
                       'candidate_sources':[]})
    return {'sites':result,'provisional':'Special Economic Zone at Duqm',
            'reason':'Same-product industrial precedent plus published dedicated power, desalination and port-export concepts. Confirm availability for this project, land, permitting and ammonia handling before selection.'}


def engineering(ref):
    # The published report is the technology benchmark; rows state preliminary selection judgments.
    columns=('stage','technology','maturity','scalability','efficiency','cost','resources','decision')
    comparisons=[
      ('Hydrogen','Alkaline electrolysis','Commercial','Modular trains','IRENA route benchmark 33–36 GJ/t NH₃ for alkaline or PEM','Request installed package quote','Demineralized water and renewable electricity','Reference option for firmed power'),
      ('Hydrogen','PEM electrolysis','Commercial','Modular trains','Same route benchmark; compare vendor load curves','Iridium and stack costs need quotation','Demineralized water and renewable electricity','Alternative for variable load'),
      ('Hydrogen','Solid oxide electrolysis','Scale-up risk','Requires project-scale guarantees','IRENA concept 26–30 GJ/t NH₃ with heat integration','Confirm stack replacement and heat integration','Steam, high-temperature heat and electricity','Exclude from reference case pending guarantees'),
      ('Nitrogen','Cryogenic air separation','Commercial','Screen for continuous large duty','Obtain vendor specific power and purity','Confirm compressor and cold box cost','Air and electricity','Reference option; size for nitrogen duty'),
      ('Nitrogen','Pressure swing adsorption','Commercial','Check parallel trains and footprint','Check purity and recovery at duty','Obtain installed package quotes','Compressed air and electricity','Compare if achievable purity and scale are documented'),
      ('Synthesis','Haber–Bosch recycle loop','Commercial','Industrial reference technology','Compare compression and recycle load at design duty','Quote reactor, recycle and recovery train','Hydrogen, nitrogen, cooling and power','Reference synthesis technology'),
      ('Synthesis','Direct electrochemical ammonia','Development-stage comparator','No project-scale delivery basis established','No comparable commercial guarantee','No bankable quote assumed','Technology-specific electricity and feed','Exclude from reference case'),
    ]
    risk=[{'hazard':'Ammonia containment and utility interruption','mitigation':'Confirm plot setbacks, consequence assessment, utility availability and offtake before advancing.'}]
    route={'name':'Alkaline hydrogen and cryogenic nitrogen with Haber–Bosch synthesis',
           'basis':'IRENA technology benchmark and preliminary reference selection. Use purchased renewable electricity; confirm offtake and utility contracts.',
           'limitations':'Conceptual process and utility boundary. Equipment and line sizing require vendor verification.',
           'technology_choices':['Alkaline electrolysis','Cryogenic air separation','Haber–Bosch recycle loop'],
           'process_blocks':['Water treatment → electrolysis → hydrogen conditioning','Air separation → nitrogen conditioning','H₂ and N₂ → synthesis and recycle → refrigeration and storage'],
           'equipment':['Demineralization package','Alkaline electrolyser trains','Cryogenic air separation unit','Feed compressor and recycle loop','Ammonia condensation and storage'],
           'diagram_edges':[['Water treatment','Alkaline electrolysis'],['Alkaline electrolysis','Hydrogen conditioning'],['Air separation','Nitrogen conditioning'],['Hydrogen conditioning','Haber–Bosch loop'],['Nitrogen conditioning','Haber–Bosch loop'],['Haber–Bosch loop','Refrigeration and storage']],
           'conceptual_controls':[{'Control objective':'Feed ratio and inventory','Concept':'Monitor H₂/N₂ ratio and synthesis-loop pressure; validate controls and protection with vendors.'}],
           'quote':ref['text'],'source_ids':[ref['id']]}
    return {'routes':[route],'stages':[],'screening_matrix':[dict(zip(columns,row),reference=IRENA) for row in comparisons],'risks':risk}


def costs(capacity, references):
    """Benchmark-matched process-only CAPEX and editable scenario assumptions."""
    fx=USD_PER_OMR
    installed=capacity*3500/fx
    rows={}
    def add(key,value,basis,links=(),status='Hypothetical screening assumption'):
        rows[key]={'value':value,'basis':basis,'links':list(links),'status':status}
    for key,share in {'equipment':.60,'installation':.14,'construction':.12,'infrastructure':.08,'engineering':.06}.items():
        add(key,installed*share,
            f'{share:.0%} hypothetical allocation of {capacity:,.0f} t/year × 3,500 USD/(t/year) ÷ {fx} USD/OMR. '
            'IRENA Table 11 South Australia, 200 kt/year, historical 3,400–3,600 USD/(t/year), excluding generation. '
            'Linear capacity proxy; allocations sum to 100%. No current cost-index adjustment or Oman vendor quote.',
            (IRENA,FX),'Hypothetical screening assumption — allocation of calculated benchmark')
    add('energy',9500,'34.2 GJ/t ÷ 0.0036 GJ/kWh; within IRENA Table 4 alkaline/PEM route range. Confirm actual integration.',(IRENA,),'Engineering estimate — converted literature benchmark')
    add('water',2.5,'Stoichiometric electrolysis water approximately 1.59 t/t NH₃; 2.5 m³/t assumed including treatment losses. Verify cooling and site balance.',(IRENA,))
    add('maintenance',installed*.025,'Screening allowance: 2.5%/year of process-installation benchmark; excludes separately modeled operating staff.',(IRENA,))
    add('labor',120*24000,'120 loaded full-time equivalents × 24,000 OMR/year; preliminary staffing and pay allowances.')
    add('working_capital',capacity*.85*(9500*.022+2.5*1.32+12+9+4)/12,
        'One month of modeled variable operating costs at 85% utilization, excluding annual staffing and maintenance.')
    assumptions={
      'utilization':(.85,'Steady-state dispatch assumption; verify renewable supply profile and outages.'),
      'hours':(7446,'8,760 × 85% equivalent full-load hours.'),
      'years':(25,'Screening economic life; verify refurbishment and stack replacement schedule.'),
      'contingency':(.15,'Screening contingency applied once; verify overlap with quoted benchmark allowances.'),
      'import_share':(.8,'80% of equipment purchases assumed imported; verify procurement split.'),
      'customs':(.05,'Illustrative equipment duty; verify HS classification and incentives.'),
      'vat_recovery':(.9,'90% recoverable VAT modeled; verify project tax treatment.'),
      'tariff':(.022,'Hypothetical delivered renewable PPA rate, 22 OMR/MWh; confirm firming and connection charges.'),
      'water_price':(1.32,'Screening water supply assumption; negotiate applicable industrial terms.'),
      'raw':(12,'Allowance for catalysts, treatment chemicals and process consumables per tonne.'),
      'other':(4,'Minor non-feed operating consumables per tonne; excludes materials in the raw cost line.'),
      'logistics':(9,'Local terminal handling and transfer per tonne, excluding ocean transport.'),
      'waste':(4,'Wastewater and solid residual handling allowance per tonne.'),
      'land':(750000,'Annual placeholder lease for industrial plot; request actual land-use terms.'),
      'overhead':(400000,'Administrative and site-service allowance separate from staffing and maintenance.'),
      'price':(260,'Hypothetical netback scenario per tonne; confirm offtake and green premium.'),
      'debt_share':(.60,'Illustrative capital structure, subject to finance approval.'),
      'loan_years':(12,'Illustrative tenor for screening.'),
      'discount':(.10,'Illustrative project hurdle rate, separate from borrowing rate.'),
      'gas':(0,'Renewable-electric process scope has no purchased natural gas; verify equipment fuel basis.'),
      'gas_price':(0,'Inactive in the stated no-gas design scenario.'),
      'land_capital':(0,'Lease model; land purchase excluded with annual rent counted separately.'),
      'byproduct':(0,'No oxygen or other by-product revenue credited pending an offtake agreement.'),
      'tax_holiday':(0,'No incentive credit until eligibility is documented.'),
    }
    for key,(value,basis) in assumptions.items():
        add(key,value,basis,status='Hypothetical screening assumption — explicitly not applicable' if value==0 else 'Hypothetical screening assumption')
    lending=next((ref for ref in references if ref.get('lending_benchmark')),None)
    if lending:
        add('interest',lending['lending_benchmark']['rate'],lending['condition'],(lending['url'],),'Engineering estimate — market lending proxy')
    return rows
