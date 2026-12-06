"""Official discovery sources and dated evidence snapshots for a failed public fetch.

Entries are observations and candidate leads. The assessment calculates all scores.
"""

OPAZ = 'https://opaz.gov.om/en'
MADAYN = 'https://madayn.om'
HYDROM = 'https://hydrom.om/Media/Pdf/Oman-Green-Hydrogen-Strategy-December-2024.pdf#page=15'
HYPORT = ('https://opaz.gov.om/en/media-center/news/2022/'
          'opaz-signs-a-second-land-reservation-agreement-with-hyport-duqm-to-set-up-a-500-mw-green-hydrogen-and-ammonia-production-plant-in-duqm')
CHECKED = '2026-12-07'
SOHAR_GUIDE = ('https://soharportandfreezone.om/wp-content/uploads/2025/04/'
               'SOHAR-Freezone-Investors-Guideline_-English-1.pdf#page=14')

# Explicitly scoped observations from official pages. A project or regional precedent
# indicates development activity, without creating capacity or commercial entitlements.
SITES = {
    'Special Economic Zone at Duqm': {
        'url': OPAZ+'/zones/special-economic-zone-at-duqm',
        'aliases': ('Duqm','SEZAD'),
        'facts': {
            'Land': 'The zone publishes an industrial usufruct process. Request a project-specific plot and annual rent.',
            'Incentives': 'OPAZ lists potential tax relief and foreign ownership arrangements, subject to eligibility.',
            'Logistics': 'The zone is near Arabian Sea shipping lanes and has an industrial export port.',
        },
        'precedent': ('Green hydrogen and ammonia project design includes renewable electricity, desalinated water, electrolysis, dedicated transmission and shipment via the Port of Duqm.', HYPORT),
    },
    'Salalah Free Zone': {
        'url': 'https://www.opaz.gov.om/en/zones/salalah-free-zone',
        'aliases': ('Salalah',),
        'facts': {
            'Infrastructure': 'The zone advertises general utility supply. Connection scope and spare capacity require confirmation.',
            'Logistics': 'This coastal zone has access to a major port for industrial trade.',
            'Land': 'Plots are allocated through an application followed by a usufruct agreement.',
            'Incentives': 'OPAZ lists potential customs and tax concessions for qualifying investors.',
        },
        'regional': ('Hydrom documents awarded hydrogen developments in the wider Dhofar region. This is regional precedent only.', HYDROM),
    },
    'Sohar Free Zone': {
        'url': OPAZ+'/zones/sohar-free-zone',
        'aliases': ('Sohar', 'Suhar', 'Sohar region', 'Suhar region', 'Suhar Free Zone', 'Sohar Port and Freezone'),
        'operator_evidence': {
            'Energy': ('The operator names Nama Distribution and Oman Electricity Transmission as grid providers. '
                       'A new connection application is required. Renewable supply and project capacity are unconfirmed.', SOHAR_GUIDE),
            'Water': ('The operator names Majis Industrial Services as the water provider. '
                      'Process-water allocation, quality and price require a supplier quote.', SOHAR_GUIDE),
        },
        'facts': {
            'Logistics': 'The zone provides access to Sohar Port and international shipping routes.',
            'Land': 'OPAZ describes plot allocation and a project usufruct agreement.',
            'Incentives': 'The operator lists potential corporate tax holidays and customs concessions subject to eligibility.',
        },
    },
    'Sur Industrial City': {
        'url': MADAYN+'/sur-industrial-city/',
        'aliases': ('Sur Industrial Estate',),
        'facts': {
            'Infrastructure': 'Madayn lists ammonia, urea, ready-mixed concrete and cement products including bricks and tiles, and identifies developed industrial plots.',
            'Gas': 'Madayn lists natural gas availability. Confirm pressure, allocation and price.',
            'Land': 'Madayn lists industrial annual rent of OMR 1 per m². Lease terms and fees require confirmation.',
            'Logistics': 'Madayn reports marine areas and proximity of 200 km to Muscat.',
        }, 'land_rate': 1,
    },
    'Al Rusayl Industrial City': {
        'url': MADAYN+'/al-rusayl-industrial-city/',
        'aliases': ('Rusayl Industrial City','Rusail Industrial City','Al Rusayl'),
        'facts': {
            'Infrastructure': 'Madayn identifies building materials, chemicals and other established industries, with shared facilities.',
            'Logistics': 'The operator describes road connectivity and access to major ports and airports.',
            'Land': 'Madayn lists industrial annual rent of OMR 1 per m². Lease terms and fees require confirmation.',
            'Incentives': 'Madayn describes potential tax and customs benefits for investors.',
        }, 'land_rate': 1,
    },
    'Samail Industrial City': {
        'url': MADAYN+'/samail-industrial-city/',
        'aliases': ('Samail Industrial Estate',),
        'facts': {
            'Infrastructure': 'Madayn lists building materials, stone processing and fully serviced industrial plots.',
            'Logistics': 'The operator identifies road connections and access to Muscat markets, ports and airports.',
            'Land': 'Madayn lists industrial annual rent of OMR 1 per m². Lease terms and fees require confirmation.',
            'Incentives': 'Madayn describes potential tax and customs benefits for investors.',
        }, 'land_rate': 1,
    },
    'Ibri Industrial City': {
        'url': MADAYN+'/ibri-industrial-city/',
        'aliases': ('Ibri Industrial Estate',),
        'facts': {
            'Infrastructure': 'Madayn describes light and medium industries, workshops and warehouses.',
            'Logistics': 'The estate offers road access to border crossings with Saudi Arabia and the UAE.',
            'Land': 'Madayn lists industrial annual rent of OMR 1 per m² for the industrial sector.',
        }, 'land_rate': 1,
    }
}


ENV_PERMIT = 'https://gov.om/en/w/get-environmental-permit-for-activities-category-a-'
MADAYN_SERVICES = 'https://www.opaz.gov.om/en/zones/industrial-estates-madayn'
DUQM_RENT = 'https://duqm.gov.om/en/invest/start-your-business/setup-running-cost'
CLAY_DEPOSITS = 'https://www.squ.edu.om/Portals/4/Docs/Twasul/2016/sep16en.pdf#page=31'
CLAY_PROCESS = 'https://www.epa.gov/sites/default/files/2020-10/documents/c11s03.pdf'
AMMONIA_CAPACITY = OPAZ+'/media-center/news/2025/signing-of-land-use-agreement-for-phases-two-and-three-of-acme-green-hydrogen-project-in-duqm'
BRICK_CAPACITY = ('https://majorprojects.planningportal.nsw.gov.au/prweb/PRRestService/mp/01/'
                  'getContent?AttachRef=MP10_0014%2120190802T053624.075+GMT#page=8')


def capacity_references(project):
    project = project.casefold()
    if 'green ammonia' in project:
        url,title,excerpt = AMMONIA_CAPACITY,'OPAZ · ACME green ammonia project phases',(
            'Phases two and three of the project will cover an area of 80 square kilometers, with each phase expected '
            'to produce approximately 71,000 tons of green hydrogen and 400,000 tons of green ammonia annually.')
    elif 'clay brick' in project:
        url,title,excerpt = BRICK_CAPACITY,'NSW planning assessment · Boral clay brick works',(
            'Brick production at a rate of 252,000 tonnes per annum (tpa).')
    else:
        return []
    return [{'url':url,'title':title,'text':excerpt,'checked':CHECKED,
             'kind':'Published comparator excerpt','topic':'capacity'}]
