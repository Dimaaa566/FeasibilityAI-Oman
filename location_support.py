import re
# Geographic aliases for discovery, not predetermined rankings or claims of suitability.
ALIASES={'Duqm':['duqm'],'Sohar':['sohar','suhar'],'Salalah':['salalah','raysut'],'Sur':['sur'],'Rusayl':['rusayl','rusail'],'Nizwa':['nizwa'],'Samail':['samail','sumail'],'Ibri':['ibri'],'Al Buraimi':['buraimi'],'Khazaen':['khazaen'],'Al Mazunah':['mazunah','mazyunah'],'Mahas':['mahas'],'Thumrait':['thumrait'],'Al Mudhaibi':['mudhaibi']}
def discover(records):
 out=[]
 for name,aliases in ALIASES.items():
  ids=[]
  for r in records:
   t=(r['title']+' '+r['text']).lower()
   if any(re.search(r'\b'+re.escape(a)+r'\b',t) for a in aliases) and re.search(r'\b(industrial|industry|plant|port|free zone|economic zone|manufacturing)\b',t):ids.append(r['id'])
  if ids:out.append({'name':name,'source_ids':ids,'basis':'Retrieved evidence mentions industrial activity or infrastructure at this location. Project-specific suitability is not established.','limitations':'Confirm utilities, land, feedstock, permits and logistics.','provisional':True})
 return sorted(out,key=lambda x:(-len(x['source_ids']),x['name']))
