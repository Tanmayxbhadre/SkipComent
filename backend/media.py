import json, math, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from . import providers

def run(args,timeout=20,logs=False):
    p=subprocess.run(args,capture_output=True,timeout=timeout,check=True,
                     env={k:v for k,v in os.environ.items() if k in ('PATH','HOME','TMPDIR','LANG','SPEECH','SPEECH_MODEL','LANGUAGE_HINT','TESSDATA_PREFIX')})
    return p.stderr.decode(errors='replace') if logs else p.stdout

def format_of(data,video):
    if video:
        if data[4:8]==b'ftyp':
            return 'mov'
        if data.startswith(b'\x1aE\xdf\xa3'):
            return 'matroska'
    else:
        if data.startswith(b'\x89PNG\r\n\x1a\n'):
            return 'png_pipe'
        if data.startswith(b'\xff\xd8\xff'):
            return 'jpeg_pipe'
        if data[:4]==b'RIFF' and data[8:12]==b'WEBP':
            return 'webp_pipe'
    raise ValueError

def read_words(files,notes):
    engine=os.getenv('OCR','auto')
    if engine in ('auto','tesseract') and shutil.which('tesseract'):
        try:
            return 'OCR', [run(['tesseract',str(p),'stdout','-l',os.getenv('OCR_LANG','eng')],6).decode() for p in files]
        except Exception:
            notes.append('Tesseract unavailable for this input.')
    if engine in ('auto','apple') and Path('.local/ocr').exists():
        try:
            return 'OCR',[' '.join(json.loads(x)) for x in run(['.local/ocr',*files]).splitlines()]
        except Exception:
            notes.append('Apple Vision unavailable.')
    if Path('.local/templates-compact.jsonl').exists():
        try:
            texts=[' '.join(json.loads(x)) for x in run([sys.executable,'backend/words_compact.py',*files],30).splitlines()]
            notes.append('Limited local word matching. Verify the suggested resource against the screenshot.')
            return 'template',texts
        except Exception:
            notes.append('Local template matching unavailable.')
    if Path('.local/templates.npz').exists():
        notes.append('Limited local word matching. Only known, clearly separated names can be read.')
        return 'template',[' '.join(json.loads(x)) for x in run([sys.executable,'backend/words.py',*files]).splitlines()]
    notes.append('OCR unavailable. Install Tesseract or run setup.')
    return 'unavailable',[]

def extract(data,video,stage,notes):
    fmt=format_of(data,video)
    signals=[]
    with tempfile.TemporaryDirectory(dir='.local',prefix='media-') as folder:
        root=Path(folder)
        src=root/'input'
        src.write_bytes(data)
        opts=['-protocol_whitelist','file','-max_alloc','67108864','-f',fmt,'-i',str(src)]
        meta=json.loads(run(['ffprobe','-v','error',*opts,'-show_entries','format=duration:format_tags=title,description,comment,synopsis,keywords:stream=codec_type,width,height,codec_name','-of','json'],8))
        for name,value in meta.get('format',{}).get('tags',{}).items():
            if isinstance(value,str):
                signals.append(('metadata',value[:1500],None))
        streams=meta['streams']
        v=next(s for s in streams if s['codec_type']=='video')
        if len(streams)>6 or not 0<v['width']*v['height']<=12000000 or max(v['width'],v['height'])>6000:
            raise ValueError
        if not video and v['width']<480:
            notes.append('Low-resolution screenshot. Try a full-size crop around the address bar or product name.')
        if video and v['codec_name'] not in ('h264','hevc','vp8','vp9','av1','mpeg4'):
            raise ValueError
        duration=float(meta['format']['duration']) if video else 0
        if video and not 0<duration<=90:
            raise ValueError
        ff=['ffmpeg','-nostdin','-hide_banner','-threads','2','-max_pixels','12000000',*opts]
        scale="scale='min(1440,iw)':'min(1440,ih)':force_original_aspect_ratio=decrease"
        select=f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{max(.8,duration/10)})+gt(scene,0.28)*gte(t-prev_selected_t,{max(.3,duration/17)})'," if video else ''
        log=run(ff+['-an','-sn','-t','90','-vf',select+scale+',format=gray,showinfo','-fps_mode','vfr','-frames:v','18' if video else '1',str(root/'%03d.pgm')],logs=True)
        stamps=[float(x) for x in re.findall(r'pts_time:\s*([\d.e+-]+)',log)]
        stage('Recognising visual elements')
        unique=[]; hashes=[]
        for i,p in enumerate(sorted(root.glob('*.pgm'))):
            with p.open('rb') as f:
                f.readline()
                w,h=map(int,f.readline().split())
                f.readline()
                pixels=f.read()
            # Uniform luma samples, retaining frames with small but visible UI changes.
            thumb=pixels[::max(1,w*h//8192)][:8192]
            if any(len(a)==len(thumb) and sum(abs(x-y) for x,y in zip(a,thumb))<len(a)*1.6 for a in hashes):
                continue
            hashes.append(thumb)
            unique.append((p,stamps[i] if video and i<len(stamps) else None))
        if not unique:
            raise ValueError
        if len(unique)>10:
            unique=[unique[round(i*(len(unique)-1)/9)] for i in range(10)]
        has_audio=video and any(s['codec_type']=='audio' for s in streams)
        def audio_track():
            audio=root/'sound.wav'
            run(ff+['-vn','-t','90','-ac','1','-ar','16000',audio])
            return audio
        with ThreadPoolExecutor(1) as pool:
            future=pool.submit(audio_track) if has_audio and os.getenv('SPEECH')!='off' else None
            kind,texts=read_words([p for p,_ in unique],notes)
        for (p,t),words in zip(unique,texts):
            signals.append((kind,words,t))
        if os.getenv('VISION_MODEL') and not any(known in word.casefold() for word in texts for known in providers.CAT):
            for p,t in unique[:2]:
                try:
                    image=p.with_suffix('.jpg')
                    run(['ffmpeg','-v','error','-i',p,image])
                    signals.extend((k,v,t) for k,v in providers.vision(image).items() if v)
                except Exception:
                    notes.append('Local vision model unavailable.')
                    break
        if has_audio:
            stage('Analysing speech')
            try:
                audio=future.result() if future else None
                if os.getenv('SPEECH')=='off':
                    notes.append('Speech disabled.')
                else:
                    rows=json.loads(run([sys.executable,'backend/speech.py',audio],65))
                    signals.extend(('speech',s,t) for s,t in rows)
            except Exception:
                notes.append('Speech unavailable. Check the local model and audio track.')
        elif video:
            notes.append('No audio track.')
    return signals
