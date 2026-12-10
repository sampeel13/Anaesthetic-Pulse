"""Free source discovery: Google News RSS and Europe PMC."""
import datetime as dt, email.utils, hashlib, html, json, re, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
NOW=dt.datetime.now(dt.timezone.utc); CUTOFF=NOW-dt.timedelta(days=90)
PATH=Path(__file__).resolve().parents[1]/'public/news.json'
SOURCES={'RCoA':'rcoa.ac.uk','Association of Anaesthetists':'anaesthetists.org','ESAIC':'esaic.org','ASA':'asahq.org','Difficult Airway Society':'das.uk.com','OAA':'oaa-anaes.ac.uk','APAGBI':'apagbi.org.uk','CPOC':'cpoc.org.uk','APSF':'apsf.org','ANZCA':'anzca.edu.au','WFSA':'wfsahq.org'}
JOURNALS=['Anaesthesia','Br J Anaesth','Anesthesiology','Eur J Anaesthesiol','Reg Anesth Pain Med','BJA Educ']
def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'AnaestheticPulse/1.0 personal news reader'}),timeout=8) as r:
        data=r.read(4_000_001)
        if len(data)>4_000_000: raise ValueError('response too large')
        return data
def clean(s): return re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]+>',' ',s or ''))).strip()
def category(t,default):
    t=t.lower()
    if re.search(r'\b(safety alert|recall|patient safety|drug alert)\b',t):return 'Safety'
    if re.search(r'\b(guidelines?|consensus|recommendations?)\b',t):return 'Guidelines'
    return default
def make(title,source,date,url,summary='',kind='News',label='Index date',link='Open indexed source'):
    if not title or not url or not CUTOFF<=date<=NOW+dt.timedelta(days=1):return None
    key=re.sub(r'\W','',title.lower()); return dict(id=hashlib.sha256(key.encode()).hexdigest()[:24],title=title,source=source,date=date.isoformat(),dateLabel=label,url=url,summary=summary,category=category(title,kind),linkLabel=link)
def org(pair):
    name,domain=pair
    try:
        url='https://news.google.com/rss/search?'+urllib.parse.urlencode({'q':f'site:{domain} when:90d','hl':'en-GB','gl':'GB','ceid':'GB:en'})
        root=ET.fromstring(fetch(url)); items=[]
        for x in root.findall('./channel/item')[:35]:
            s=x.find('source'); host=urllib.parse.urlparse(s.get('url','') if s is not None else '').hostname or ''
            if not (host==domain or host.endswith('.'+domain)):continue
            title=clean(x.findtext('title')); suffix=' - '+(s.text or '') if s is not None else ''
            if suffix and title.endswith(suffix):title=title[:-len(suffix)]
            try: d=email.utils.parsedate_to_datetime(x.findtext('pubDate')).astimezone(dt.timezone.utc)
            except (ValueError,TypeError):continue
            a=make(title,name,d,x.findtext('link'),'',label='Search index date')
            if a:items.append(a)
        return items,{'name':name,'status':f'Index available · {len(items)} items (coverage not guaranteed)'}
    except Exception as e:return [],{'name':name,'status':'Collection unavailable · '+type(e).__name__}
def research():
    name='Europe PMC research'
    try:
        q='('+' OR '.join('JOURNAL:"'+j+'"' for j in JOURNALS)+') AND FIRST_PDATE:['+CUTOFF.date().isoformat()+' TO '+NOW.date().isoformat()+']'
        url='https://www.ebi.ac.uk/europepmc/webservices/rest/search?'+urllib.parse.urlencode({'query':q,'format':'json','resultType':'core','pageSize':100,'sort':'FIRST_PDATE_D desc'})
        items=[]
        for x in json.loads(fetch(url)).get('resultList',{}).get('result',[]):
            if x.get('source')!='MED' or not x.get('id'):continue
            try:d=dt.datetime.fromisoformat(x['firstPublicationDate']).replace(tzinfo=dt.timezone.utc)
            except (KeyError,ValueError):continue
            abstract=clean(x.get('abstractText')); license=clean(x.get('license')).lower()
            excerpt=('Abstract excerpt: '+' '.join(abstract.split()[:22])+'…') if abstract and license in ('cc0','cc by','cc-by') else ''
            a=make(clean(x.get('title')),clean(x.get('journalInfo',{}).get('journal',{}).get('title')) or 'Journal research',d,'https://pubmed.ncbi.nlm.nih.gov/'+x['id']+'/',excerpt,'Research','First publication date','Open PubMed record')
            if a:items.append(a)
        return items,{'name':name,'status':f'Available · {len(items)} records'}
    except Exception as e:return [],{'name':name,'status':'Collection unavailable · '+type(e).__name__}
def main():
    old=json.loads(PATH.read_text()); all_items={a['id']:a for a in old['items'] if dt.datetime.fromisoformat(a['date'])>=CUTOFF}; statuses=[]
    with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(org,SOURCES.items()))
    for items,status in results+[research()]:
        statuses.append(status)
        for a in items:all_items[a['id']]=a
    payload={'updated':NOW.isoformat(),'items':sorted(all_items.values(),key=lambda a:a['date'],reverse=True)[:500],'sources':statuses}
    PATH.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
