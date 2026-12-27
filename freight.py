"""Public fields for the fictional freight records and bounded answers about them."""
import re,json
from datetime import date, datetime, timezone

FIELDS=['summary','start','mode','movement','equipment','service','cargo','quantity','weight','handling',
        'document','gateway','hub_time','original_eta','duration','actual','unavailable']
GUIDE="""Additional freight topics:
summary = full shipment details. start = date dispatched, start date or departure. eta = end date or final delivery estimate.
mode = how transported, air, sea, road or ship. movement = how the journey works, transfers. equipment = which flight, vessel, truck, container or voyage.
carrier = company transporting. service = shipping speed or tier. cargo = what is inside. quantity = how many packages. weight = mass.
handling = instructions or special care. document = waybill or lading reference. gateway = ports or airports. hub_time = expected port or airport arrival.
original_eta = first promised date. duration = total shipping time from start to end. actual = actual completion date. unavailable = information outside these records.
Never confuse a date sent with an arrival date. A request asking for start and end dates and mode needs start, eta, mode.
"""

def enrich(db,order,zone):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='freight_profiles'").fetchone():return order
    row=db.execute('SELECT data FROM freight_profiles WHERE code=?',(order['code'],)).fetchone()
    if not row or not order['history']:return order
    p=json.loads(row['data'])
    scans=order['history']
    last=scans[0]
    finished=last['status']=='Delivered'
    p['delivered']=datetime.fromisoformat(last['at']).astimezone(zone(last['city'])).date().isoformat() if finished else None
    p['end']=p['delivered'] if finished else last['eta']
    p['original_eta']=next((s['eta'] for s in reversed(scans) if s.get('eta')),None)
    p['days']=(date.fromisoformat(p['end'])-date.fromisoformat(p['start'])).days if p['end'] else None
    if p.get('hub_eta'):
        p['hub_time']=datetime.fromisoformat(p['hub_eta']).astimezone(zone(order['destination'])).strftime('%B %-d, %Y at %-I:%M %p %Z')
    order['freight']=p
    return order

def topics(q,prior,guesses,base):
    """Recognize combinations, then resolve paraphrases with the local model."""
    def matches(pat):
        return re.search(r'\b(?:'+pat+r')\b',q) is not None
    items=[]
    def add(field):
        if field not in items:items.append(field)
    if matches(r'^(?:and |what about )?(?:its |the )?(?:number|reference|id|name)$'):
        if re.search('flight|plane|air|ship|boat|sea|truck|vehicle|mode|transport',prior):return ['equipment']
    if matches(r'full (?:report|details|information|summary)|all (?:the |my )?(?:data|details|information|info)|everything|overview|summari[sz]e|summary|shipment details|tell me about (?:this|my) shipment'):
        return ['summary']
    if matches(r'start(?:ing)? ?(?:dates?|data|time)|startdate|start and end|when .*started|when .*left|date of shipment|departure day|dispatched on|^when did (?:it|my shipment) go$|date (?:sent|shipped|of dispatch|of departure)|ship(?:ping)? date|dispatch date|depart(?:ure)? date|when (?:did|was|has|is) .*?(?:start|leave|depart|go out|sent|shipped|ship|dispatch|dispatched|begin)|when (?:sent|shipped|dispatched)|what day .*(?:left|leave|sent|ship)|(?:start|started|dispatch|departed) on|departed when|^start$|^departure$|^when did it start$'):
        add('start')
    if matches(r'original (?:date|delivery|eta|estimate|arrival|end)|originally (?:due|expected|promised|scheduled)|first (?:estimate|eta)|before the delay'):
        add('original_eta')
    if matches(r'actual (?:end|delivery|arrival|completion)|completion date|date delivered') or (matches(r'when (?:was|did) .*?(?:delivered|arrive)') and not matches('will|expected|estimate|scheduled')):
        add('actual')
    if matches(r'end(?:ing)? ?(?:dates?|data|time)|start and end|when .*ends?|when will .*finish|when will .*be delivered|new eta|new date|current eta|estimated end|arrive by|final delivery date|finish date|^end$|expected (?:end|arrival|date|delivery)|due date|revised (?:date|eta)|arrival date|when (?:will|does) (?:it|the shipment) (?:end|finish|arrive)|when .+ (?:due|expected)|when will i (?:receive|get)'):
        add('eta')
    if matches(r'how (?:many (?:calendar )?days|long) (?:does|did|will|is) .*(?:take|transit|journey|trip|overall)|how long from|total (?:days|time|journey)|duration|transit time|from (?:pickup|start) to (?:finish|delivery|end)|days in transit|how long has .*been (?:in transit|on the road|travelling|traveling)'):
        add('duration')
    if matches(r'(?:port|airport|terminal|dock|vessel|flight|ship) (?:eta|arrival|arrive|due|land|dock)|(?:when|what time|eta|date).*\b(?:port|airport|terminal|land|dock|landed|docking)|(?:flight|vessel|ship) .*(?:arrive|land|dock)|eta (?:at|for|to) .*\b(?:port|airport)'):
        add('hub_time')
    if matches(r'(?:when|what time|date|has|did|was) .*\b(?:ship|flight|plane|vessel|boat|container) .*(?:leave|take off|depart|sail|left|loaded)|(?:flight|ship|vessel) departure|when .*take off|(?:was|is|when) .*loaded|when .*set sail'):
        items=[t for t in items if t not in ('start','hub_time')]
        add('departure_scan')
    if matches(r'which (?:airports?|ports?|terminal)|port of (?:origin|loading|discharge|arrival)|departure airport|what (?:port|airport)|from which (?:port|airport)|gateways?|(?:air)?ports? used'):
        add('gateway')
    if matches(r'flight (?:number|no|id)|which flight|what flight|vessel|which ship|ship name|name of (?:the )?ship|voyage|container|truck (?:number|no|id)|vehicle (?:number|no|id)|which (?:truck|vehicle)|equipment|plane number|aircraft|registration'):
        add('equipment')
    if matches(r'way ?bill|bill of lading|awb|bol number|freight document'):
        add('document')
    if matches(r'how .*travel|is it a ship|(?:the|a|on) ship|shipping type|how .*getting here|how .*get here|(?:how|what) .*(?:mov(?:e|ing|ed)|transported|shipped|travell?ing|travell?ed|sent|carried|being delivered|coming)|transport(?:ation)?|modes?|means of transport|shipping method|method of (?:shipping|transport|delivery)|by (?:a |the )?(?:air|sea|ship|road|truck|plane|boat|land|van|train|rail)|air|airfreight|plane|ocean|sea|road|land freight|ground|truck|boat|train|rail|fly|flown|flew|sail(?:ing|ed)?|on a ship|^ship$|^how was it shipped$'):
        add('mode')
    if matches(r'how .*(?:moving|moved|move it)|transfers?|legs|last mile|final mile|how .*(?:get there|reach me)|door to door|different stages|transport route|how .*get from|how .*going from'):
        add('movement')
    if matches(r'carrier|courier company|shipping company|company (?:handling|carrying|shipping)|who (?:is |was )?(?:shipping|moving|carrying|transporting|handling|delivering)|courier name|airline|shipping line'):
        add('carrier')
    if matches(r'service (?:type|level|tier)|shipping speed|type of service|priority|express|economy|standard|which service|what service|^service$'):
        add('service')
    if matches(r'contents?|inside|goods|products?|items?|cargo|commodity|what .*(?:shipping|sending|carrying|in the (?:box|package)|package contain)|description of (?:goods|shipment)'):
        add('cargo')
    if matches(r'how many (?!days|hours|weeks|miles|stops)|number of (?:boxes|packages|pieces|cartons|parcels|pallets)|quantity|package count|pieces|boxes|pallets|cartons|^count$'):
        add('quantity')
    if matches(r'weigh(?:s|t|ing|ed)?|heavy|mass|kilograms?|kilos?|kg|kgs|lbs?|pounds?'):
        add('weight')
    if matches(r'handling instructions|special handling|^handling$|fragile|care instructions|special instructions|signature required|(?:do|will) .* (?:sign|signature)|need .*signature|require .*signature|must .*sign|keep dry|unloading|forklift'):
        add('handling')
    if matches(r'address|drivers? (?:name|phone)|driver.s (?:name|phone|number)|phone|contact|email|personal details|postal code|zip code|serial number|dimensions?|size|height|width|length|insurance|insured|temperature|customs|fuel|license plate|registration|invoice|distance|how many miles|latitude|longitude'):
        add('unavailable')
    if matches(r'and (?:the )?(?:end|arrival|delivery)$') and 'start' in items:add('eta')
    if matches(r'and (?:the )?(?:start|departure)$'):add('start')
    if matches(r'(?:what|how) about (?:the )?(?:end|arrival|delivery)$'):add('eta')
    if 'departure_scan' in items and not matches('and|also|,'):return ['departure_scan']
    if 'hub_time' in items:
        if not matches(r'final|delivery date|end date|when will i (?:receive|get)|home|door'):items=[x for x in items if x!='eta']
        if not matches(r'by air|by sea|mode|by road|transport'):items=[x for x in items if x!='mode']
    if 'movement' in items and 'mode' in items:items.remove('mode')
    if 'equipment' in items and 'mode' in items and not matches('mode|by (?:air|sea|road)'):items.remove('mode')
    if 'actual' in items and 'eta' in items:
        if matches('will .*delivered|when will .*arrive') and 'start' in items:items.remove('actual')
        elif not matches(r'expected|estimated'):items.remove('eta')
    if 'cargo' in items and 'quantity' in items and not matches(r'contents|what.s inside|what is inside|goods|cargo|what (?:items|products)'):items.remove('cargo')
    # Avoid introducing unrelated model guesses into a direct field request.
    if not items:
        if 'summary' in guesses and not any(t in base for t in ('where','delay','pickup','history')):return ['summary']
        return base
    wants_final=matches(r'end ?date|delivery date|end data|enddate|when (?:will|can|do).* (?:receive|delivered|get|arrive)|(?:final|delivery) eta|when is it due|and when|also when|and (?:the )?eta|and (?:the )?arrival|revised')
    if wants_final and ('hub_time' not in items or matches(r'final|delivery date|end date')) and 'actual' not in items:add('eta')
    if 'original_eta' in items and 'eta' in items and not matches(r'revised|now|new date|current|and .*(?:date|eta)'):items.remove('eta')
    if 'duration' in items and 'eta' in items and not wants_final:items.remove('eta')
    if 'unavailable' in items and not matches(r'and|also|,'):return ['unavailable']
    if 'time' in base and matches(r'time of delivery|delivery time|what time will .*arrive|what time .+ delivered|by [0-9]|before [0-9]|after [0-9]|[0-9] *(?:pm|am)') and 'hub_time' not in items:
        if 'eta' in items:items.remove('eta')
        add('time')
    if matches(r'where (?:is|are|was) (?:my |the )?(?:order|shipment|it|parcel|package|cargo|truck|ship|plane|container)(?: now| currently)?(?:$| and|,|\?)|current location|last location|where is it now|where.s my (?:shipment|order)'):add('where')
    if matches(r'origin|destination|route|where .*from|where .*going|where .*headed|from and to') and 'gateway' not in items:
        for t in ('origin','destination','route'):
            if t in base:add(t)
    if 'where' in base and matches(r'where (?:is|are|was)|location|whereabouts') and not any(x in items for x in ['gateway','hub_time','equipment','origin','destination','route']):add('where')
    if 'next' in base and matches('next (?:stop|location|hub|port)'):add('next')
    if 'delay' in base and not matches('before the delay') and matches('delay|delayed|late|why'):add('delay')
    if 'history' in base and matches('history|scan|timeline'):add('history')
    if matches('status'):add('status')
    if 'eta' in base and not any(t in items for t in ['time','original_eta','actual','duration','hub_time']) and matches('delivery date|estimated delivery|eta|when will it be delivered|when will it arrive|when is it due|when will i get it'):add('eta')
    if len(items)>1 and 'unavailable' in items:items.remove('unavailable');items.append('unavailable')
    return items

def nice(iso):
    return date.fromisoformat(iso).strftime('%B %-d, %Y')

def format_detail(t,p,q,order,voice,city,origin,dest,topics):
    if t not in FIELDS and t not in ('carrier','next','departure_scan'):return None
    if t=='unavailable':
        if re.search('driver|phone|email|address|contact|postal|zip',q):
            return 'I can share shipment details, but I don’t have personal contact information or street addresses.'
        return 'That detail isn’t in the tracking record.'
    if not p:
        if t=='actual' and order['history'][0]['status']=='Delivered':
            return 'It was delivered in '+city+' on '+order['history'][0]['local_time']+'.'
        return 'I don’t have that information for this shipment.'
    done=bool(p['delivered'])
    mode=p['mode']
    unit=p['unit']+('s' if p['quantity']!=1 else '')
    pieces=f"{p['quantity']} {unit}"
    weight=f"{p['kg']:g} kilograms" if voice else f"{p['kg']:g} kg"
    if re.search(r'\b(lb|lbs|pounds?)\b',q):weight=f"{p['kg']*2.20462262:.1f} pounds"
    if t=='summary':
        end=('Delivered on ' if done else 'Estimated delivery is ')+nice(p['end'])+'.' if p.get('end') else 'No delivery date is on file.'
        return (f"{p['carrier']} shipped {pieces} of {p['goods'].lower()} by {mode.lower()} from {origin} to {dest}. "
                f"The total weight is {weight}. It left on {nice(p['start'])}. {end} "
                f"The last scan was in {city}. Its status is {order['history'][0]['status'].lower()}.")
    if t=='departure_scan':
        scan=next((s for s in order['history'] if s['status']=='Loaded on vessel'),None) if 'loaded' in q else next((s for s in order['history'] if s['status']=='In transit' and s.get('note')),None)
        return (scan['note']+' The scan was recorded on '+scan['local_time']+'.') if scan else 'There’s no matching departure scan on file.'
    if t=='start':return f"It shipped from {origin} on {nice(p['start'])}."
    if t=='original_eta':
        return f"The original estimate was {nice(p['original_eta'])}." if p['original_eta'] else 'I don’t have the original estimate.'
    if t=='actual':return 'It was delivered on '+nice(p['delivered'])+'.' if done else 'There’s no actual delivery date yet. '+('The estimate is '+nice(p['end'])+'.' if p['end'] else '')
    if t=='duration':
        if 'been' in q or 'so far' in q:
            if not done:
                days=(datetime.now(timezone.utc).date()-date.fromisoformat(p['start'])).days
                return f"It shipped on {nice(p['start'])}, {days} calendar day{'s' if days!=1 else ''} ago."
        if p.get('days') is None:return 'I don’t have both dates to calculate transit time.'
        days=p['days']
        return ('Delivery took ' if done else 'The estimated transit time is ')+str(days)+(' calendar day' if days==1 else ' calendar days')+' from dispatch.'
    if t=='mode':
        if mode=='Air':return 'It travels by air between airports, with road transport for pickup and final delivery.'
        if mode=='Sea':return 'It travels by sea between ports, with truck transport at both ends.'
        return ('It went' if done else 'It’s traveling')+' by road, using '+('a truck and a local van.' if p['vehicle']=='Delivery van' else 'a truck.')
    if t=='movement':
        return ('The main leg is by '+mode.lower()+'. ' if 'mode' not in topics else '')+p['movement']
    if t=='carrier':return f"The carrier is {p['carrier']}."
    if t=='service':return f"The service is {p['service'].lower()}."
    if t=='cargo':return f"The shipment contains {p['goods'].lower()}."
    if t=='quantity':return f"The shipment has {pieces}."
    if t=='weight':
        amount=re.search(r'\b(over|above|more than|heavier than|less than|lighter than|under|below) (\d+(?:\.\d+)?)\s*(kg|kilogram|lb|pound)',q)
        lead=''
        if amount:
            bound=float(amount[2])/(2.20462262 if amount[3] in ('lb','pound') else 1)
            over=amount[1] in ('over','above','more than','heavier than')
            lead='Yes. ' if (p['kg']>bound if over else p['kg']<bound) else 'No. '
        return lead+f"The total shipment weight is {weight}." 
    if t=='handling':return p['handling']
    if t=='document':
        if 'waybill' not in p:return 'There’s no freight document number in this record.'
        return ('The air waybill is ' if mode=='Air' else 'The bill of lading is ')+p['waybill']+'.'
    if t=='equipment':
        if mode=='Sea':
            if 'flight' in q and not re.search(r'ship|vessel|container',q):return 'There’s no flight on this sea shipment.'
            if 'container' in q and not re.search('voyage|vessel|ship name',q):return f"The container number is {p['container']}."
            return f"The vessel is the {p['reference']}, voyage {p['voyage']}. The container is {p['container']}."
        if re.search(r'container|vessel|voyage|ship name',q):return 'No ocean vessel or container is listed for this shipment.'
        if 'flight' in q and mode!='Air':return 'There’s no flight on this road shipment.'
        if re.search(r'\b(?:truck|van)\b',q) and mode!='Road':return 'The road vehicle number isn’t on file.'
        return f"The {p['vehicle'].lower()} reference is {p['reference']}."
    if t=='gateway':
        return f"It goes from {p['gateway']} to {p['arrival']}." if p.get('gateway') else 'The route is entirely by road. No airport or seaport is involved.'
    if t=='hub_time':
        if not p.get('hub_time'):return 'There’s no airport or port arrival on this road shipment.'
        return f"The estimated arrival at {p['arrival']} is {p['hub_time']}. That’s a transfer point before final delivery."
    if t=='next':
        if done:return 'Delivery is complete. There’s no further stop.'
        return 'The next planned stop is '+p['next']+'.' if p.get('next') else 'There’s no next stop on file.'
