"""CSV-grounded entity resolution; no guessed driver IDs or silent ambiguities."""
import csv
import re
import unicodedata
from pathlib import Path
from .intent_specs import BY_NAME, EXTRA_REQUIRED
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA = PROJECT_ROOT / 'milestone1' / 'data' / 'raw'
GRAPH_SCOPE = PROJECT_ROOT / 'milestone2'
ID_COLUMNS = {
    'drivers.csv': 'driverId',
    'constructors.csv': 'constructorId',
    'circuits.csv': 'circuitId',
    'races.csv': 'raceId',
}

def norm(s):
    s=unicodedata.normalize('NFKD',s or '')
    s=''.join(c for c in s if not unicodedata.combining(c)).lower()
    s=re.sub(r'[^a-z0-9]+',' ',s)
    return ' '.join(s.split())

def rows(file):
    key = ID_COLUMNS[file]
    # Use M1 raw records for names and aliases, but only resolve IDs present
    # in the unchanged M2 graph. M1 also contains later seasons absent there.
    with (GRAPH_SCOPE/file).open(encoding='utf-8-sig',newline='') as f:
        graph_ids = {row[key] for row in csv.DictReader(f)}
    with (DATA/file).open(encoding='utf-8-sig',newline='') as f:
        raw = list(csv.DictReader(f))
    missing = graph_ids - {row[key] for row in raw}
    if missing:
        raise ValueError(f'{file}: {len(missing)} graph IDs have no Milestone 1 raw record')
    return [row for row in raw if row[key] in graph_ids]

class F1Entities:
    def __init__(self):
        self.drivers=rows('drivers.csv')
        self.constructors=rows('constructors.csv')
        self.circuits=rows('circuits.csv')
        self.races=rows('races.csv')
        self.driver_aliases={}
        self.constructor_aliases={}
        self.circuit_aliases={}
        self.race_aliases={}
        for d in self.drivers:
            for alias in [f"{d['forename']} {d['surname']}",d['surname']]:
                self._add(self.driver_aliases,alias,d)
        for c in self.constructors:
            for alias in [c['name'],c['constructorRef']]:self._add(self.constructor_aliases,alias,c)
        for c in self.circuits:
            for alias in [c['name'],c['location'],c['circuitRef']]:self._add(self.circuit_aliases,alias,c)
        for r in self.races:
            for alias in [r['name'],re.sub(r' Grand Prix$',' GP',r['name'],flags=re.I)]:self._add(self.race_aliases,alias,r)
        # Alias mappings are resolved to IDs already present in the supplied CSV, never fabricated.
        for alias,reference in {'redbull':'red_bull','red bull racing':'red_bull','mercedes amg':'mercedes','merc':'mercedes','mclaren f1':'mclaren'}.items():
            for c in self.constructors:
                if norm(c['constructorRef'])==norm(reference):self._add(self.constructor_aliases,alias,c)
        for alias,location in {'silverstone':'Silverstone','spa':'Spa','monza':'Monza'}.items():
            for c in self.circuits:
                if norm(c['location'])==norm(location):self._add(self.circuit_aliases,alias,c)
        for alias,racename in {'british gp':'British Grand Prix','monaco gp':'Monaco Grand Prix','qatar gp':'Qatar Grand Prix','italian gp':'Italian Grand Prix','german gp':'German Grand Prix','miami gp':'Miami Grand Prix'}.items():
            for r in self.races:
                if norm(r['name'])==norm(racename):self._add(self.race_aliases,alias,r)
        self.race_aliases={k:v for k,v in self.race_aliases.items() if len(k)>=4}

    def _add(self,store,alias,row):
        key=norm(alias)
        if len(key)>=3:
            values=store.setdefault(key,[])
            if row not in values:values.append(row)

    def matches(self,text,aliases):
        # Word boundaries and longest-first avoid substring matches (e.g. 'ham' in 'hamilton').
        q=norm(text)
        matches=[]
        for alias in sorted(aliases,key=lambda x:(-len(x),x)):
            if re.search(r'(?<!\w)'+re.escape(alias)+r'(?!\w)',q):
                if not any(re.search(r'(?<!\w)'+re.escape(alias)+r'(?!\w)',k) for k,_ in matches):
                    matches.append((alias,aliases[alias]))
        # Avoid both short city/circuit alias and whole circuit alias for same mention.
        return sorted(matches,key=lambda item:q.find(item[0]))

    def extract(self,text,intent,metric=None,previous=None):
        previous=previous or {}
        q=norm(text)
        years=[int(x) for x in re.findall(r'\b(?:19|20)\d{2}\b',text)]
        slots={}
        ambiguous=[]
        if years:
            slots['year']=years[0]
            if len(years)>1:
                slots['start_year']=years[0];slots['end_year']=years[1]
            elif re.search(r'\b(from|since|between)\b',q):
                slots['start_year']=years[0]
        # Resolve each driver match, longest first, dedup by ID while retaining ambiguity.
        dm=self.matches(text,self.driver_aliases)
        driver_candidates=[]
        for alias,candidates in dm:
            unique={d['driverId']:d for d in candidates}
            if len(unique)>1:
                ambiguous.append({'type':'driver','name':alias,'options':[
                    {'id':int(x['driverId']),'name':x['forename']+' '+x['surname']} for x in unique.values()]})
            elif unique:
                driver_candidates.append(next(iter(unique.values())))
        driver_candidates=list({d['driverId']:d for d in driver_candidates}.values())
        if driver_candidates:
            slots['driver_id']=int(driver_candidates[0]['driverId'])
            if len(driver_candidates)>1:
                slots['driver_a_id']=int(driver_candidates[0]['driverId'])
                slots['driver_b_id']=int(driver_candidates[1]['driverId'])
        cm=self.matches(text,self.constructor_aliases)
        constructors=list({c['constructorId']:c for _,group in cm for c in group}.values())
        if len(constructors)==1:slots['constructor_id']=int(constructors[0]['constructorId'])
        elif len(constructors)>1:ambiguous.append({'type':'constructor','name':cm[0][0], 'options':[{'id':int(c['constructorId']),'name':c['name']} for c in constructors]})
        circuits=list({c['circuitId']:c for _,group in self.matches(text,self.circuit_aliases) for c in group}.values())
        if len(circuits)==1:slots['circuit_id']=int(circuits[0]['circuitId'])
        elif len(circuits)>1:ambiguous.append({'type':'circuit','name':'circuit/location','options':[{'id':int(c['circuitId']),'name':c['name']} for c in circuits]})
        # Race names appear in multiple seasons. Circuit-fact questions are different:
        # they need the venue, NOT a particular race edition.
        race_matches=self.matches(text,self.race_aliases)
        if race_matches:
            candidates=list({r['raceId']:r for _,group in race_matches for r in group}.values())
            if intent == 'circuit_facts':
                # A year narrows the question to a particular edition if provided.
                if years:
                    candidates=[r for r in candidates if int(r['year'])==years[0]]
                venue_ids={int(r['circuitId']) for r in candidates}
                if len(venue_ids)==1 and 'circuit_id' not in slots:
                    slots['circuit_id']=next(iter(venue_ids))
                elif len(venue_ids)>1 and 'circuit_id' not in slots:
                    ambiguous.append({'type':'circuit','name':race_matches[0][0],
                                      'message':'This Grand Prix has used multiple circuits; please name the venue'})
            else:
                if years:candidates=[r for r in candidates if int(r['year'])==years[0]]
                if len(candidates)==1:
                    slots['race_id']=int(candidates[0]['raceId'])
                    slots['year']=int(candidates[0]['year'])
                    slots['circuit_id']=int(candidates[0]['circuitId'])
                elif len(candidates)>1:
                    ambiguous.append({'type':'race','name':race_matches[0][0],
                                      'message':'Specify race year (and round if needed)'})
        # If user only specified a circuit and season, resolve a race only when UNIQUE.
        if 'race_id' not in slots and 'circuit_id' in slots and 'year' in slots:
            candidates=[r for r in self.races if int(r['circuitId'])==slots['circuit_id'] and int(r['year'])==slots['year']]
            if len(candidates)==1:slots['race_id']=int(candidates[0]['raceId'])
            elif len(candidates)>1 and intent in ('race_results','qualifying_performance','grid_position_gains','pit_stops_strategy','podium_prediction'):
                ambiguous.append({'type':'race','name':'circuit and year','message':'Multiple races: specify Grand Prix'})
        # No new intent: keep old resolved slots, overwrite ONLY explicit new values.
        merged={**previous,**slots}
        if intent=='head_to_head' and len(driver_candidates)==1 and 'driver_a_id' in previous and 'driver_b_id' in previous:
            # User explicitly named one driver; never guess which of the two to replace.
            ambiguous.append({'type':'follow_up','name':'driver replacement','message':'Specify which driver to replace'})
        required=list(BY_NAME[intent].required) if intent in BY_NAME else []
        required+=list(EXTRA_REQUIRED.get((intent,metric),()))
        # Avoid accidentally allowing a stale race ID when user changed year or circuit.
        if previous and any(k in slots for k in ('year','circuit_id')) and 'race_id' not in slots:
            merged.pop('race_id',None)
        missing=[s for s in dict.fromkeys(required) if s not in merged]
        if intent=='head_to_head' and len(driver_candidates)==2:
            merged.pop('driver_id',None)
        return {'entities':merged,'missing':missing,'ambiguous':ambiguous,'needs_clarification':bool(missing or ambiguous)}
