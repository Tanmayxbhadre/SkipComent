"""Controlled fixtures from locally executed help screens. No network."""
import json,subprocess,shlex
from pathlib import Path
root=Path('.local/samples')
root.mkdir(parents=True,exist_ok=True)
truth=json.loads(Path('tests/benchmark/truth.json').read_text())
subprocess.run(['swiftc','-module-cache-path','.local/modules','tests/benchmark/terminal.swift','-o','.local/terminal'],check=True)
def render(name,text):
    subprocess.run(['.local/terminal',root/(name+'.png')],input=text.encode(),check=True)
for i,(cmd,_) in enumerate(truth['commands']):
    p=subprocess.run(shlex.split(cmd),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=10)
    output=p.stdout.decode(errors='replace').replace(str(Path.home()),'~')
    assert len(output)>80
    render(str(i),'$ '+cmd+'\n\n'+output)
    if i==0:
        render('hidden','\n'.join(output.splitlines()[6:14]))
render('empty','$ echo "Comment to get my private link"\nComment to get my private link')
for i,(items,style) in enumerate(truth['videos']):
    order=['hidden'] if style=='hidden' else list(map(str,items)) or ['empty']
    frame=.45 if style=='fast' else 1.5
    playlist=root/'sequence.txt'
    playlist.write_text(''.join(f"file '{name}.png'\nduration {frame}\n" for name in order)+f"file '{order[-1]}.png'\n")
    cmd=['ffmpeg','-v','error','-y','-f','concat','-safe','1','-i',playlist]
    if style=='silence':
        cmd+=['-f','lavfi','-i','anullsrc=r=16000:cl=mono','-shortest']
    cmd+=['-vf','fps=12'+(',gblur=sigma=6' if style=='blur' else ''),'-pix_fmt','yuv420p','-c:v','libx264','-threads','3',root/f'{i}.mp4']
    subprocess.run(cmd,check=True,timeout=20)
