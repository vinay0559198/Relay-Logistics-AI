"""Compare recorded scans and final delivery dates without making new promises."""
import calendar
import re
from datetime import date

MONTHS = {word.lower(): i for i in range(1,13)
          for word in (calendar.month_name[i],calendar.month_abbr[i])}
MONTHS['sept'] = 9
ORDINALS = dict(enumerate((
    'first second third fourth fifth sixth seventh eighth ninth tenth eleventh '
    'twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth '
    'nineteenth twentieth').split(), 1))
ORDINALS.update({20+i:'twenty '+ORDINALS[i] for i in range(1,10)})
ORDINALS.update({30:'thirtieth',31:'thirty first'})
DAY_NAMES = {v:k for k,v in ORDINALS.items()}
CARDINALS = ('one two three four five six seven eight nine ten eleven twelve thirteen '
             'fourteen fifteen sixteen seventeen eighteen nineteen twenty').split()
CARDINALS += ['twenty '+w for w in CARDINALS[:9]] + ['thirty','thirty one']
DAY_NAMES.update({word:i for i,word in enumerate(CARDINALS,1)})
DAY_WORDS = '|'.join(sorted(DAY_NAMES,key=len,reverse=True)).replace(' ',r'[ -]')
MONTH_WORDS = '|'.join(MONTHS)
DATE = re.compile(
    rf'\b(?:(?P<month>{MONTH_WORDS})\.?\s+(?:the )?(?P<day>\d{{1,2}}(?:st|nd|rd|th)?|{DAY_WORDS})'
    r'|(?<!\d/)(?P<num>\d{1,2})/(?P<d>\d{1,2}))'
    r'(?:(?:,?\s+|/)(?P<year>20\d{2})\b)?\b(?!/\d)'
    r'|\b(?P<iso>\d{4}-\d{2}-\d{2})\b')

def mask_dates(text):
    # Keep original offsets for extracting the tracking number and question.
    return DATE.sub(lambda m: 'x' * len(m[0]), text)

def followup(q,previous):
    # "What about the 29th?" refers to the month in the last deadline question.
    day = re.fullmatch(r'(?:and |what about |how about )?(?:the )?(\d{1,2}(?:st|nd|rd|th))',q)
    last = deadline(previous) if day else None
    if not last or last[0]=='clarify':
        return q
    match=last[1]
    month=match['month'] or (match['iso'][5:7] if match['iso'] else match['num'])
    if month.isdigit() and 1<=int(month)<=12:month=calendar.month_name[int(month)].lower()
    year=match['year'] or (match['iso'][:4] if match['iso'] else '')
    return f'{last[0]} {month} {day[1]} {year}'.strip()

def deadline(q):
    """Return a comparison and its target. Port calls and dispatch have their own dates."""
    if re.search(r'\b(port|airport|terminal|flight|dock|land|pickup|pick up|ship|depart|dispatch|scan|shipped|sent|loaded|started|leave|departed)\b',q) and not re.search(r'\b(delivery|delivered|my door|receive|get it)\b',q):
        return None
    if re.search(r'\b(changed|happened|was it delayed|update|last seen|location|where was)\b',q) and not re.search(r'\b(arrive|arriving|delivered|receive|get it)\b',q):
        return None
    match = DATE.search(q)
    if not match:
        return None
    before = q[:match.start()].strip()
    op = re.search(r'\b(by|on or before|before|after|on|no later than|earlier than|later than|until|for)(?: the)?$',before)
    if not op and not re.search(r'\b(deadline|due|arrive|arriving|delivery|delivered|receive|make it|what about|how about|in time|expect|need it|get it)\b',before) and before:
        return None
    if (op and op[1]=='until') or len(list(DATE.finditer(q)))>1:
        return 'clarify',match
    return (op[1] if op else 'by'),match

def target_date(match, reference):
    if match['iso']:
        return date.fromisoformat(match['iso'])
    month = int(match['num']) if match['num'] else MONTHS[match['month']]
    day = match['day'] or match['d']
    day = int(re.match(r'\d+',day)[0]) if day[0].isdigit() else DAY_NAMES[day.replace('-',' ')]
    # For a yearless date use the occurrence closest to the recorded delivery date.
    if match['year']:
        return date(int(match['year']),month,day)
    options = []
    for year in (reference.year,reference.year-1,reference.year+1):
        try:options.append(date(year,month,day))
        except ValueError:pass
    return min(options,key=lambda dt:abs((dt-reference).days))

def compare_deadline(q, end, done, today):
    target = deadline(q)
    if target is None or target[0]=='clarify':
        return 'Which single delivery date should I check? You can say “by December 28.”'
    if not end:
        return 'There’s no delivery date on record yet, so I can’t check that deadline.'
    actual = date.fromisoformat(end)
    op,match = target
    try:
        requested = target_date(match, actual)
    except ValueError:
        return 'That date isn’t valid. Please give a month, day and year.'
    def fmt(d):return d.strftime('%B %-d, %Y')
    if not done and actual < today:
        return f'The {fmt(actual)} estimate has passed. I can’t confirm a new date until the carrier updates it.'
    diff = (actual-requested).days
    if op in ('before','earlier than'):meets=diff<0
    elif op in ('after','later than'):meets=diff>0
    elif op in ('on','for'):meets=diff==0
    else:meets=diff<=0
    lead = ('Yes. ' if meets else 'No. ') if done else ('It looks likely. ' if meets else 'That looks unlikely. ')
    text = ('It was delivered on ' if done else 'The current delivery estimate is ')+fmt(actual)+'.'
    days = abs(diff)
    distance = 'one day' if days==1 else f'{days} days'
    relation = ('the same day you asked about' if not diff else
                distance+(' after ' if diff>0 else ' before ')+fmt(requested))
    return lead+text+' That’s '+relation+'.'

def shift_text(original, current, delivered=False):
    if not original or not current:
        return 'There aren’t enough delivery estimates to compare.'
    start,end = (date.fromisoformat(d) for d in (original,current))
    diff = (end-start).days
    def fmt(d):return d.strftime('%B %-d, %Y')
    if not diff:
        return ('It was delivered on the estimated date, ' if delivered else
                'The delivery estimate is unchanged at ')+fmt(end)+'.'
    amount = ('one day' if abs(diff)==1 else f'{abs(diff)} days')+(' later' if diff>0 else ' earlier')
    if delivered:
        return f'It was delivered on {fmt(end)}, {amount} than the original estimate of {fmt(start)}.'
    return f'Delivery is now estimated for {fmt(end)}, {amount} than the original {fmt(start)} estimate.'

def compare_scans(order,read_city):
    scans=order['history']
    last=scans[0]
    if len(scans)<2:
        return f'There’s only one scan so far. It shows “{last["status"]}” in {read_city(last["city"])}.'
    prev=scans[1]
    def describe(event):return '“'+event['status']+'” in '+read_city(event['city'])
    if describe(last)==describe(prev):
        text=f'The two latest scans both show {describe(last)}.'
    else:
        text=f'The status changed from {describe(prev)} to {describe(last)}.'
    if last.get('note'):text+=' '+last['note'].removesuffix(' The carrier revised the delivery estimate.')
    end = order.get('freight',{}).get('end') or last.get('eta')
    if prev.get('eta') and end:
        text+=' '+shift_text(prev['eta'],end,last['status']=='Delivered')
    return text
