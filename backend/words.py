"""Conservative template OCR for clean horizontal catalogue words only."""
import base64
import json
import sys
import numpy as np

def runs(mask, gap=0):
    indices = np.flatnonzero(mask)
    if indices.size:
        for row in np.split(indices, np.flatnonzero(np.diff(indices)>gap+1)+1):
            yield row[0], row[-1]+1

def shape(a):
    y,x=np.nonzero(a)
    a=a[y.min():y.max()+1,x.min():x.max()+1]
    h,w=a.shape
    reduced=a[np.ix_(((np.arange(24)+.5)*h/24).astype(int),((np.arange(96)+.5)*w/96).astype(int))]
    return w/h, reduced.flatten()

def build():
    data=[]
    with open('.local/bank') as f:
        for line in f:
            name,raw=line.split()
            a=np.frombuffer(base64.b64decode(raw),dtype=np.uint8).reshape(64,640)>120
            if a.any():
                data.append((name,*shape(a)))
    names,ratios,masks=zip(*data)
    np.savez_compressed('.local/templates.npz',names=names,ratios=ratios,masks=masks)

def read(path):
    with open(path,'rb') as f:
        assert f.readline()==b'P5\n'
        w,h=map(int,f.readline().split())
        assert f.readline()==b'255\n'
        pixels=np.frombuffer(f.read(),dtype=np.uint8).reshape(h,w)
    found=set()
    for a in (pixels>150,pixels<105):
        limit=400
        for top,bottom in runs(a.any(axis=1)):
            height=bottom-top
            if not 9<=height<=130:
                continue
            band=a[top:bottom]
            for left,right in runs(band.any(axis=0),int(height*.34)):
                if right-left<height or limit<=0:
                    continue
                limit-=1
                ratio,mask=shape(band[:,left:right])
                ids=np.flatnonzero(abs(ratios/ratio-1)<.1)
                if ids.size:
                    templates=masks[ids]
                    score=(templates & mask).sum(1)/(templates | mask).sum(1)
                    if score.max()>=.71:
                        found.add(str(names[ids[score.argmax()]]))
    return sorted(found)

if __name__=='__main__':
    if sys.argv[1]=='build':
        build()
    else:
        with np.load('.local/templates.npz') as z:
            names,ratios,masks=z['names'],z['ratios'],z['masks']
        for file in sys.argv[1:]:
            print(json.dumps(read(file)))
