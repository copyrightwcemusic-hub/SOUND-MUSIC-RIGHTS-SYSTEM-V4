from __future__ import annotations
import os, re, time, hmac, hashlib, base64, asyncio, tempfile, subprocess, json
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional
import httpx
from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import create_engine, String, DateTime, Float, Text, Integer, select, desc
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / '.env')
DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./sound_v4.db')
connect_args = {'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
Session = sessionmaker(bind=engine, expire_on_commit=False)
class Base(DeclarativeBase): pass
class Scan(Base):
    __tablename__ = 'scans'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    source_type: Mapped[str] = mapped_column(String(20))
    source_name: Mapped[str] = mapped_column(String(500), default='')
    source_url: Mapped[str] = mapped_column(Text, default='')
    provider: Mapped[str] = mapped_column(String(40), default='')
    status: Mapped[str] = mapped_column(String(40), default='no_match')
    result_json: Mapped[str] = mapped_column(Text, default='{}')
Base.metadata.create_all(engine)

app = FastAPI(title='SOUND Music Rights System API', version='4.0.0')
app.mount('/static', StaticFiles(directory=ROOT/'static'), name='static')

class YoutubeRequest(BaseModel): url: str
class SettingsRequest(BaseModel): provider: Optional[str] = None

async def acr_identify(data: bytes, filename: str) -> dict:
    host = os.getenv('ACRCLOUD_HOST', '').strip()
    key, secret = os.getenv('ACRCLOUD_ACCESS_KEY', ''), os.getenv('ACRCLOUD_ACCESS_SECRET', '')
    if not (host and key and secret): raise RuntimeError('ACRCloud chưa được cấu hình API credentials.')
    if len(data) > 5 * 1024 * 1024: raise RuntimeError('Mẫu âm thanh vượt giới hạn 5 MB của Identification API.')
    timestamp = str(int(time.time())); dtype = 'audio'; uri = '/v1/identify'
    sign_text = '\n'.join(['POST', uri, key, dtype, '1', timestamp])
    signature = base64.b64encode(hmac.new(secret.encode(), sign_text.encode(), hashlib.sha1).digest()).decode()
    async with httpx.AsyncClient(timeout=45) as client:
        r = await client.post('https://' + host + uri,
            data={'access_key':key,'sample_bytes':str(len(data)),'timestamp':timestamp,'signature':signature,'data_type':dtype,'signature_version':'1'},
            files={'sample':(filename, data, 'application/octet-stream')})
        r.raise_for_status(); return r.json()

async def audd_identify(data: bytes, filename: str) -> dict:
    token = os.getenv('AUDD_API_TOKEN', '')
    if not token: raise RuntimeError('AudD chưa được cấu hình API token.')
    endpoint = os.getenv('AUDD_ENDPOINT', 'https://api.audd.io/')
    async with httpx.AsyncClient(timeout=90) as client:
        r = await client.post(endpoint, data={'api_token':token, 'return':'apple_music,spotify'}, files={'file':(filename,data,'application/octet-stream')})
        r.raise_for_status(); return r.json()

async def recognize(data: bytes, filename: str) -> tuple[str, dict]:
    preferred = os.getenv('PRIMARY_PROVIDER', 'acrcloud').lower()
    providers = [('acrcloud', acr_identify), ('audd', audd_identify)]
    providers.sort(key=lambda x: x[0] != preferred)
    errors=[]
    for name, fn in providers:
        try:
            raw = await fn(data, filename)
            return name, normalize(name, raw)
        except Exception as e: errors.append(f'{name}: {str(e)}')
    raise RuntimeError('Không nhận diện được qua API. ' + ' | '.join(errors))

def normalize(provider: str, raw: dict) -> dict:
    if provider == 'acrcloud':
        m = (raw.get('metadata') or {}).get('music') or []
        items=[]
        for x in m:
            artists=x.get('artists') or []
            items.append({'title':x.get('title'),'artist':', '.join(a.get('name','') for a in artists),
              'album':(x.get('album') or {}).get('name'), 'release_date':x.get('release_date'),
              'isrc':(x.get('external_ids') or {}).get('isrc'), 'upc':(x.get('external_ids') or {}).get('upc'),
              'score':x.get('score'), 'acrid':x.get('acrid'), 'label':(x.get('label') or {}).get('name')})
        return {'status_code':raw.get('status',{}).get('code'), 'matches':items, 'raw':raw}
    x=raw.get('result') or {}
    return {'status_code':raw.get('status'),'matches':[{'title':x.get('title'),'artist':x.get('artist'),
      'album':x.get('album'),'release_date':x.get('release_date'),'isrc':x.get('isrc'),'upc':x.get('upc'),
      'score':x.get('score'),'label':x.get('label'),'timecode':x.get('timecode')} ] if x else [], 'raw':raw}

_mb_lock = asyncio.Lock(); _mb_last = 0.0
async def musicbrainz_enrich(title: str, artist: str='') -> dict:
    global _mb_last
    if not title: return {}
    async with _mb_lock:
        wait = 1.05 - (time.monotonic()-_mb_last)
        if wait > 0: await asyncio.sleep(wait)
        _mb_last=time.monotonic()
    q=f'recording:"{title}"' + (f' AND artist:"{artist}"' if artist else '')
    try:
        async with httpx.AsyncClient(timeout=20, headers={'User-Agent':'SOUND-Music-Rights-System/4.0 (metadata lookup)'}) as c:
            r=await c.get('https://musicbrainz.org/ws/2/recording/',params={'query':q,'fmt':'json','limit':5}); r.raise_for_status(); data=r.json()
        out=[]
        for rec in data.get('recordings',[]):
            rel=(rec.get('releases') or [{}])[0]
            artists=rec.get('artist-credit') or []
            out.append({'title':rec.get('title'),'artist':''.join(a.get('name','') if isinstance(a,dict) else str(a) for a in artists),
              'mbid':rec.get('id'),'length_ms':rec.get('length'),'first_release_date':rec.get('first-release-date'),
              'release_title':rel.get('title'),'release_date':rel.get('date'),'country':rel.get('country'),
              'isrcs':rec.get('isrcs',[])})
        return {'recordings':out}
    except Exception as e: return {'error':str(e),'recordings':[]}

def get_video_id(url: str) -> str:
    m=re.search(r'(?:youtu\.be/|youtube\.com/(?:watch\?.*v=|embed/|shorts/))([A-Za-z0-9_-]{11})',url)
    if not m: raise HTTPException(400,'URL YouTube không hợp lệ hoặc không nhận diện được video ID.')
    return m.group(1)
async def youtube_metadata(url: str) -> dict:
    vid=get_video_id(url); key=os.getenv('YOUTUBE_API_KEY','')
    if not key: return {'video_id':vid,'url':url,'metadata_status':'not_configured','note':'Chưa cấu hình YouTube Data API key; chưa đọc được metadata video.'}
    async with httpx.AsyncClient(timeout=20) as c:
        r=await c.get('https://youtube.googleapis.com/youtube/v3/videos',params={'part':'snippet,contentDetails','id':vid,'key':key}); r.raise_for_status(); data=r.json()
    item=(data.get('items') or [None])[0]
    if not item: return {'video_id':vid,'url':url,'metadata_status':'not_found'}
    s=item.get('snippet',{}); return {'video_id':vid,'url':url,'metadata_status':'ok','title':s.get('title'),'channel_title':s.get('channelTitle'),'published_at':s.get('publishedAt'),'description':s.get('description','')[:500]}

def save_scan(source_type, source_name, source_url, provider, result):
    matches=result.get('matches') or []
    status='recognized' if matches else ('no_match' if result.get('status_code') in (0,'success',None) else 'no_match')
    with Session() as db:
        row=Scan(source_type=source_type,source_name=source_name,source_url=source_url,provider=provider,status=status,result_json=json.dumps(result,ensure_ascii=False))
        db.add(row); db.commit(); db.refresh(row)
        return {'id':row.id,'created_at':row.created_at.isoformat(),'source_type':source_type,'source_name':source_name,'source_url':source_url,'provider':provider,'status':status,'result':result}

@app.get('/', response_class=HTMLResponse)
async def home(): return (ROOT/'static'/'index.html').read_text(encoding='utf-8')
@app.get('/api/health')
async def health():
    return {'ok':True,'version':'4.0.0','providers':{'acrcloud':bool(os.getenv('ACRCLOUD_HOST') and os.getenv('ACRCLOUD_ACCESS_KEY') and os.getenv('ACRCLOUD_ACCESS_SECRET')),'audd':bool(os.getenv('AUDD_API_TOKEN')),'youtube_data':bool(os.getenv('YOUTUBE_API_KEY')),'youtube_content_id':bool(os.getenv('YOUTUBE_CONTENT_MANAGER_ENABLED')=='true')},'database':'connected'}
@app.post('/api/scan/audio')
async def scan_audio(file: UploadFile=File(...)):
    allowed={'.mp3','.wav','.m4a','.ogg','.flac','.aac','.mp4','.wma'}
    ext=Path(file.filename or '').suffix.lower()
    if ext not in allowed: raise HTTPException(415,'Định dạng chưa hỗ trợ. Dùng MP3, WAV, M4A, OGG, FLAC, AAC hoặc MP4.')
    data=await file.read()
    if not data: raise HTTPException(400,'File rỗng.')
    if len(data)>100*1024*1024: raise HTTPException(413,'File tối đa 100 MB.')
    try:
        provider, result=await recognize(data,file.filename or 'audio')
        matches=result.get('matches') or []
        if matches:
            enrich=await musicbrainz_enrich(matches[0].get('title') or '',matches[0].get('artist') or '')
            result['metadata_enrichment']=enrich
        result['copyright_assessment']={'status':'unverified','message':'Nhận diện âm thanh không chứng minh quyền sở hữu hoặc vi phạm bản quyền. Không có truy vấn Content ID ở bước này.'}
        return save_scan('audio',file.filename or '', '',provider,result)
    except RuntimeError as e: raise HTTPException(503,str(e))
    except httpx.HTTPError as e: raise HTTPException(502,f'Lỗi dịch vụ nhận diện: {str(e)}')
@app.post('/api/scan/youtube')
async def scan_youtube(body: YoutubeRequest):
    meta=await youtube_metadata(body.url)
    # A URL is not fetched/extracted here. Recognition requires an authorized audio URL or uploaded file.
    result={'youtube':meta,'matches':[],'content_id':{'status':'not_available','message':'Content ID không được truy vấn: cần quyền Content Manager do YouTube cấp.'},'copyright_assessment':{'status':'unverified','message':'Metadata video không xác minh chủ sở hữu bản quyền.'},'next_step':'Tải file âm thanh mà bạn có quyền sử dụng lên Audio Scanner để nhận diện.'}
    return save_scan('youtube',meta.get('title') or body.url,body.url,'youtube_data_api' if meta.get('metadata_status')=='ok' else 'youtube_metadata_only',result)
@app.get('/api/history')
async def history(limit:int=Query(100,ge=1,le=500)):
    with Session() as db:
        rows=db.scalars(select(Scan).order_by(desc(Scan.created_at)).limit(limit)).all()
        return [{'id':x.id,'created_at':x.created_at.isoformat(),'source_type':x.source_type,'source_name':x.source_name,'source_url':x.source_url,'provider':x.provider,'status':x.status,'result':json.loads(x.result_json)} for x in rows]
@app.get('/api/history/{scan_id}')
async def history_item(scan_id:int):
    with Session() as db:
        x=db.get(Scan,scan_id)
        if not x: raise HTTPException(404,'Không tìm thấy lượt quét.')
        return {'id':x.id,'created_at':x.created_at.isoformat(),'source_type':x.source_type,'source_name':x.source_name,'source_url':x.source_url,'provider':x.provider,'status':x.status,'result':json.loads(x.result_json)}
@app.get('/api/report.csv')
async def report_csv():
    import csv, io
    with Session() as db: rows=db.scalars(select(Scan).order_by(desc(Scan.created_at))).all()
    buf=io.StringIO(); w=csv.writer(buf); w.writerow(['ID','Created At','Source Type','Source','Provider','Status','Song','Artist','ISRC'])
    for x in rows:
        result=json.loads(x.result_json); m=(result.get('matches') or [{}])[0]
        w.writerow([x.id,x.created_at.isoformat(),x.source_type,x.source_name,x.provider,x.status,m.get('title',''),m.get('artist',''),m.get('isrc','')])
    return StreamingResponse(iter([buf.getvalue()]),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename=sound_v4_report.csv'})
@app.get('/api/report.json')
async def report_json(): return await history(500)
