"""Deterministic, rule-based intent classifier; no ML dependencies."""
import re
from .intent_specs import LABELS, METRIC_CUES

# Priority is explicit: winning 'pole' is qualifying, not race result.
PATTERNS = {
 'podium_prediction':[r'\bpredict\b',r'\bprobability\b.{0,45}\bpodium\b',r'\bpodium\b.{0,45}\b(chance|likelihood|probability)\b',r'\b(chance|likelihood)\b.{0,30}\bpodium\b'],
 'pit_stops_strategy':[r'\bpit[ -]?stops?\b',r'\bpitting\b',r'\bstop duration\b'],
 'grid_position_gains':[r'\b(grid|starting position|start position)\b.{0,70}\b(gain|lost|drop|lose|improv|climb|positions?|places?)\b',r'\b(gain|lost|drop|climb|improv)\b.{0,55}\b(grid|places?|positions?)\b'],
 'qualifying_performance':[r'\bpole\b',r'\bqualify\b',r'\bqualifying\b',r'\boutqualif',r'\bq[123]\b',r'\bqualified first\b'],
 'head_to_head':[r'\bhead[ -]to[ -]head\b',r'\b(vs\.?|versus)\b',r'\b(compare|comparison|outperform)\b.{0,90}\b(driver|hamilton|norris|ricciardo|alonso|bottas|verstappen|leclerc|ocon)\b',r'\bwho finished ahead\b'],
 'circuit_facts':[r'\b(circuit|track)\b.{0,50}\b(locat|country|city|altitude|elevation)\b',r'\b(where|which country|how high|altitude|elevation)\b.{0,65}\b(circuit|track|monza|silverstone|spa|bahrain|red bull ring)\b',r'\b(races held|hosted|grand prix held)\b'],
 'driver_circuit_performance':[r'\b(driver|hamilton|alonso|verstappen|vettel|leclerc|norris)\b.{0,65}\b(at|in)\b.{0,25}\b(circuit|track|monza|silverstone|spa|monaco)\b',r'\b(average finish|wins|podiums|starts)\b.{0,60}\b(at|around)\b.{0,30}\b(monza|silverstone|monaco|spa|circuit|track)\b'],
 'constructor_performance':[r'\b(team|constructor|ferrari|mercedes|mclaren|williams|red bull|redbull|alpine|haas|sauber|renault)\b.{0,80}\b(point|win|podium|reliab|classified|finish rate)\b',r'\b(point|win|podium|reliab)\b.{0,65}\b(team|constructor|ferrari|mercedes|mclaren|williams|red bull|redbull|alpine|haas|sauber|renault)\b'],
 'season_and_history':[r'\b(changed|switched|moved) teams?\b',r'\b(season|year)\b.{0,45}\b(leader|standings|drivers|constructors|teams|participants)\b',r'\b(how many|number of|count)\b.{0,25}\b(drivers|teams|constructors)\b',r'\b(who|which driver)\b.{0,40}\bled\b.{0,30}\bpoints\b'],
 'driver_season_performance':[r'\b(points|wins?|victories|podiums|average finish(?:ing position)?|podium finishes)\b.{0,90}\b(\d{4}|season|career|driver|hamilton|leclerc|verstappen|alonso|norris)\b',r'\b(driver|hamilton|leclerc|verstappen|alonso|norris)\b.{0,90}\b(points|wins?|victories|podiums|average finish(?:ing position)?|podium finishes)\b'],
 'race_results':[r'\b(who won|winner|who finished first|who took first|top ten|top 10|podium finishers|race results?|final classification)\b',r'\b(who|which driver)\b.{0,30}\b(won|finished first)\b'],
}

# Phrase matching on out-of-scope requires POSITIVE evidence, not simply a weak similarity.
OUT_PATTERNS = [r'\bweather\b',r'\bsalar(y|ies)\b',r'\bfootball\b',r'\brecipe\b',r'\bstock price\b',r'\btyre compound\b',r'\btelemetry\b',r'\bsprint points\b',r'\bwill it rain\b']

def classify(text: str, previous_intent: str | None = None) -> dict:
    q = text.lower().strip()
    if any(re.search(x,q) for x in OUT_PATTERNS):
        return {'intent':'out_of_scope','confidence':'rule','reason':'explicit unsupported domain'}
    # Domain-specific precedence resolves overlapping keywords deterministically.
    if re.search(r'\b(vs\.?|versus|head[ -]to[ -]head|compare|ahead more often)\b',q):
        return {'intent':'head_to_head','confidence':'rule','reason':'comparison cue'}
    if re.search(r'\b(predict|prediction|podium probability|chances? of (a )?podium|chance of finishing on the podium|pre.race podium|finishes top three)\b',q):
        return {'intent':'podium_prediction','confidence':'rule','reason':'prediction cue'}
    if re.search(r'\b(grid|starting|start)\b.{0,75}\b(gain|lost|drop|improv|climb|places?|positions?)\b',q) or re.search(r'\b(gain|lost|drop|climb|improv)\w*\b.{0,60}\b(grid|places?|positions?)\b',q) or 'grid-to-finish' in q:
        return {'intent':'grid_position_gains','confidence':'rule','reason':'grid change cue'}
    if re.search(r'\b(team|constructor|ferrari|mercedes|mclaren|williams|red bull|redbull|alpine|haas|sauber|renault)\b',q) and re.search(r'\b(point|win|victor|podium|reliab|classified|finish rate)\w*\b',q):
        return {'intent':'constructor_performance','confidence':'rule','reason':'constructor and statistic cues'}
    if re.search(r'\b(leader|led|standings|competed|switched teams|racing in|took part)\b',q) and re.search(r'\b(19|20)\d{2}\b',q):
        return {'intent':'season_and_history','confidence':'rule','reason':'season participation/leader cue'}
    hits=[]
    for intent,patterns in PATTERNS.items():
        score=sum(bool(re.search(p,q)) for p in patterns)
        if score: hits.append((score,intent))
    if not hits:
        # Only follow-ups with clear elliptical/slot language inherit intent.
        if previous_intent in LABELS and previous_intent != 'out_of_scope' and re.fullmatch(r'(and |what about |how about |in |for )?.{1,45}\??',q) and (re.search(r'\b(?:19|20)\d\d\b',q) or q.startswith(('and ','what about ','how about '))):
            return {'intent':previous_intent,'confidence':'cached','reason':'elliptical follow-up'}
        return {'intent':None,'confidence':'uncertain','reason':'no supported rule matched; request rephrase'}
    hits.sort(key=lambda a:(-a[0],list(PATTERNS).index(a[1])))
    return {'intent':hits[0][1],'confidence':'rule','reason':'matching pattern','alternatives':[i for _,i in hits[1:3]]}

def detect_metric(intent: str, text: str) -> str | None:
    q=text.lower()
    if intent=='grid_position_gains':
        if any(x in q for x in ('most','largest','biggest')) and any(x in q for x in ('gain','climb','improv')):return 'largest_gain'
        if any(x in q for x in ('most','largest','biggest')) and any(x in q for x in ('lost','dropped','fell')):return 'largest_loss'
    if intent=='qualifying_performance' and 'qualified first' in q:return 'pole'
    if intent=='driver_season_performance' and 'average finishing position' in q:return 'average_finish'
    for metric, cues in METRIC_CUES.get(intent,{}).items():
        if any(c in q for c in cues):return metric
    return None
