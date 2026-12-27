import os,json,sys
from pathlib import Path
os.environ['NUMBA_CACHE_DIR']=str(Path('.local/numba').resolve())
model=os.getenv('SPEECH_MODEL','tiny')
lang=os.getenv('LANGUAGE_HINT') or None
if os.getenv('SPEECH')=='faster':
    from faster_whisper import WhisperModel
    decoder=WhisperModel(model,device='cpu',compute_type='int8',local_files_only=True)
    segments,_=decoder.transcribe(sys.argv[1],language=lang,vad_filter=True)
    rows=[(s.text,s.start) for s in segments if s.no_speech_prob<.65]
else:
    import whisper,torch
    torch.set_num_threads(4)
    if not model.isalnum():
        raise ValueError
    path=Path.home()/'.cache'/'whisper'/(model+'.pt')
    decoder=whisper.load_model(str(path),device='cpu')
    output=decoder.transcribe(sys.argv[1],language=lang,fp16=False,temperature=0,condition_on_previous_text=False)
    rows=[(s['text'],s['start']) for s in output['segments'] if s['no_speech_prob']<.65]
print(json.dumps(rows))
