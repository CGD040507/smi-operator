"""SMI fault-stick fitting, time domain. Source volumes are always read-only."""
from pathlib import Path
import argparse
import hashlib
import json
import re

import numpy as np
from scipy import ndimage as nd
from scipy.interpolate import PchipInterpolator


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def source(root, spec, shape=None):
    path = (root / spec['path']).resolve(strict=True)
    require(path.is_relative_to(root), 'Source outside input root')
    if spec.get('sha256'):
        require(digest(path) == spec['sha256'].lower(), f'Input changed: {path.name}')
    if shape is None:
        return
    dtype = np.dtype(spec['dtype'])
    require(dtype.kind in 'ifu', 'Numeric data required')
    if path.suffix.lower() == '.npy':
        data = np.load(path, mmap_mode='r', allow_pickle=False)
        require(data.shape == tuple(shape) and data.dtype == dtype, f'Layout mismatch: {path}')
        return data
    raise ValueError('Convert volumes and horizons to numeric NPY arrays with verified axes first')

class Survey:
    def __init__(self, cfg, root):
        self.cfg = cfg
        self.shape = tuple(cfg['shape'])
        require(len(self.shape)==3 and min(self.shape)>1, 'Invalid L,T,time dimensions')
        self.origin = np.array(cfg['origin_LT'], int)
        self.start = np.array(cfg['grid_start_LT'], int)-self.origin
        self.step = np.array(cfg['step_LT'], int)
        require(np.all(self.step>0) and np.all(self.start>=0) and
                np.all(self.start<self.shape[:2]), 'Invalid grid')
        self.xy = np.asarray(cfg['xy_origin'], float)
        self.mat = np.asarray([cfg['xy_per_L'],cfg['xy_per_T']], float)
        self.inverse = np.linalg.inv(self.mat)
        self.dt = cfg['dt_ms']
        lo, hi = cfg['samples']
        require(self.dt>0 and 0<=lo<hi<=self.shape[2] and hi-lo>=25, 'Invalid time window')
        self.begin = cfg['t0_ms']+lo*self.dt
        self.end = self.begin+(hi-lo-1)*self.dt
        if 'survey' in cfg:
            source(root,cfg['survey'])
        self.horizons = {}
        for label, spec in cfg['horizons'].items():
            v = source(root,spec,self.shape[:2]).astype(float)
            v[~np.isfinite(v) | (v==spec.get('null',-9999))] = np.nan
            require(np.isfinite(v).any(), f'Empty horizon: {label}')
            self.horizons[label] = v
        require(self.horizons, 'Horizon required')
        self.a, self.c = [source(root,cfg[key],self.shape)[:,:,lo:hi]
                          for key in ('amplitude','coherence')]
        for k in range(0,len(self.a),16):
            part = self.c[k:k+16]
            require(np.isfinite(self.a[k:k+16]).all() and np.isfinite(part).all()
                    and part.min()>=0 and part.max()<=1.0001, 'Check amplitude, coherence or nulls')
        require(cfg['primary'] in ('T','L'), 'Choose T or L')
        self.swap = cfg['primary']=='L'
        self.ref = float(cfg['coherence_reference'])
        require(0<self.ref<=1 and cfg['amplitude_scale']>0, 'Check amplitude/attribute calibration')

    def directions(self):
        a = self.a.swapaxes(0,1) if self.swap else self.a
        self.attr = self.c.swapaxes(0,1) if self.swap else self.c
        n,m,z = a.shape
        self.d0 = np.empty((n-1,m,z),np.uint8)
        self.d1 = np.empty((n,m-1,z),np.uint8)
        # Overlap by a line for the normal component. 13-sample local energy.
        for k in range(0,n,16):
            q = a[k:k+17].astype('f')/self.cfg['amplitude_scale']
            energy = nd.uniform_filter1d(q*q,13,axis=2)
            for axis,target in enumerate((self.d0,self.d1)):
                diff = np.diff(q,axis=axis)
                den = (.025+energy[:-1]+energy[1:] if axis==0
                       else .025+energy[:,:-1]+energy[:,1:])
                power = nd.uniform_filter1d(diff*diff,13,axis=2)
                target[k:k+16] = (np.clip(power/den,0,.8)*255)[:16].astype(np.uint8)

    def evidence(self,j,i,time):
        k = round((time-self.begin)/self.dt)
        require(11<=k<self.attr.shape[2]-11, 'Need 11 context samples beyond rod endpoints')
        inds = np.arange(max(0,int(i)-10),min(len(self.d0),int(i)+11))
        def cut(v):
            return v[inds,max(j-4,0):j+5,k-11:k+12].mean((1,2))
        loss = np.clip((self.ref-cut(self.attr))*1600,0,160)
        return inds+.5, nd.gaussian_filter(.93*cut(self.d0)+loss+.42*cut(self.d1),.72)


def regularize(times,v,schedule):
    knots = np.arange(*schedule)
    require(len(knots)>1 and knots[0]<=times.min() and knots[-1]>=times.max()
            and np.all(np.diff(knots)>0), 'Invalid common time axis')
    stack = []
    for ti,vi in zip(times,v):
        # Only edge padding for along-strike filtering, never exported as longer sticks.
        vals = np.interp(knots,ti,vi)
        vals += np.minimum(knots-ti[0],0)*(vi[4]-vi[0])/(ti[4]-ti[0])
        vals += np.maximum(knots-ti[-1],0)*(vi[-1]-vi[-5])/(ti[-1]-ti[-5])
        stack.append(vals)
    smooth = nd.gaussian_filter(np.array(stack),(1.42,3.),mode='nearest')
    return np.array([np.interp(ti,knots,si) for ti,si in zip(times,smooth)])


def fit(s, fault):
    axis = s.cfg['primary']
    p = 'LT'.index(axis)
    b = 1-p
    name = fault['name']
    ctrl = np.asarray(fault['controls'],float)
    sign = fault['sign']
    require(sign in (-1,1) and ctrl.ndim==2 and len(ctrl)>=2 and ctrl.shape[1]>=3 and
            np.isfinite(ctrl).all() and np.all(np.diff(ctrl[:,0])>0), f'Check anchors: {name}')
    ctrl[:,0] -= s.origin[p]
    ctrl[:,1:] -= s.origin[b]
    require((ctrl[:,0] % 1 == 0).all() and np.all(sign*np.diff(ctrl[:,1:],axis=1)>=0)
            and ctrl[:,1:].min()>=0 and ctrl[:,1:].max()<s.shape[b], f'Check dip/range: {name}')
    js = np.arange(int(ctrl[0,0]),int(ctrl[-1,0])+1,s.step[p])
    require(js[0]>=s.start[p] and js[-1]<s.shape[p] and js[-1]==ctrl[-1,0]
            and (js[0]-s.start[p])%s.step[p]==0, f'Off-grid endpoints: {name}')
    anchors = PchipInterpolator(ctrl[:,0],ctrl[:,1:])(js)
    top,bot = [np.broadcast_to(fault[k],len(js)) for k in ('top_ms','bottom_ms')]
    require(np.isfinite(top).all() and np.isfinite(bot).all() and np.all(top<bot), f'Invalid top/base: {name}')
    times = np.linspace(top,bot,13).T
    raw, guides = [], []
    for j,row,ti in zip(js,anchors,times):
        guide = PchipInterpolator(np.linspace(0,1,len(row)),row)(np.linspace(0,1,13))
        require(np.all(sign*np.diff(guide)>=-1e-6), 'Non-monotone surface; split branch')
        guides.append(guide)
        picks = []
        for i,w in zip(guide,ti):
            I,R = s.evidence(j,i,w)
            R = np.minimum(R,240)
            weight = np.exp((R-3.5*(I-i)**2-R.max())/12)
            picks.append((I@weight)/weight.sum())
        raw.append(picks)
    guides = np.array(guides)
    v = guides+nd.gaussian_filter(np.clip(raw-guides,-3.3,3.3),(.78,.83),mode='nearest')
    if fault.get('smooth_ms'):
        v = regularize(times,v,fault['smooth_ms'])
    v = sign*np.maximum.accumulate(sign*v-np.arange(13)*.12,axis=1)+sign*np.arange(13)*.12
    require(np.isfinite(v).all() and v.min()>=0 and v.max()<=s.shape[b]-1,
            'Rod outside survey; inspect controls')
    def point(j,i,tm):
        return (j,i,tm) if p==0 else (i,j,tm)
    rods = [(axis,int(j+s.origin[p]),[point(j,i,tm) for i,tm in zip(row,zs)])
            for j,row,zs in zip(js,v,times)]
    # Derived orthogonal sticks. Never bridge a missing primary section.
    for i in range(s.start[b],s.shape[b],s.step[b]):
        seg = []
        def finish():
            if len(seg)>=2 and np.ptp([q[2] for q in seg])>s.cfg.get('min_span_ms',24):
                rods.append(('LT'[b],int(i+s.origin[b]),seg.copy()))
            seg.clear()
        for j,row,zs in zip(js,v,times):
            if row.min()<=i<=row.max():
                seg.append(point(j,i,np.interp(sign*i,sign*row,zs)))
            else:
                finish()
        finish()
    return rods


def export(s,out,groups):
    header = ['G&G Format FaultStick File from PEGETE','='*36,'X  .m','Y  .m','T  .ms',
              'FaultStick Start End Sign','FaultName','='*36,'~Values']
    path = out/'faults.dat'
    with path.open('x',encoding='ascii',newline='\r\n') as fp:
        for h in header:
            fp.write('# '+h+'\n')
        for name,rods in groups.items():
            for axis,line,pts in rods:
                for k,(i,j,z) in enumerate(pts):
                    x,y = s.xy+np.array([i,j])@s.mat
                    code = 1 if k==0 else 3 if k==len(pts)-1 else 2
                    fp.write(f' {x:13.3f} {y:13.3f} {z:10.3f}  {code}  {name}\n')
    return path


def readback(s,path):
    groups = {}
    pts = []
    for row in path.read_text(encoding='utf-8-sig').splitlines():
        if not row.strip() or row.lstrip().startswith('#'):
            continue
        x,y,z,flag,name = row.split()
        require(flag in ('1','2','3') and (flag=='1')== (not pts), 'Invalid start/end codes')
        if flag=='1':
            active = name
        require(re.fullmatch(r'[A-Za-z0-9_-]+',name) and active==name, 'Fault changed within a stick')
        ij = (np.array([float(x),float(y)])-s.xy)@s.inverse
        require(np.all(ij>=-.001) and np.all(ij<=np.array(s.shape[:2])-1+.001)
                and s.begin<=float(z)<=s.end, 'XY or time outside window')
        pts.append([*ij,float(z)])
        if flag=='3':
            v = np.asarray(pts)
            axes = np.where(np.ptp(v[:,:2],axis=0)<.001)[0]
            require(len(axes)==1,'Ambiguous or non-orthogonal stick')
            p = axes[0]
            j = round(v[0,p])
            require(abs(j-v[0,p])<.001 and j>=s.start[p] and (j-s.start[p])%s.step[p]==0,
                    'Off-grid stick')
            v[:,p] = j
            groups.setdefault(name,[]).append(('LT'[p],int(j+s.origin[p]),v))
            pts = []
    require(groups and not pts,'Empty or incomplete DAT')
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--preview',action='store_true')
    mode.add_argument('--audit',type=Path)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding='utf-8-sig'))
    root,out = args.root.resolve(strict=True), args.out.resolve()
    require(not out.is_relative_to(root), 'Use a new output directory outside source data')
    require(not out.exists(), 'Output already exists; choose another name')
    for fault in cfg.get('faults',[]):
        require(fault.get('status') in ('candidate','revised'), 'Set candidate or revised for each fault')
    s = Survey(cfg,root)
    out.mkdir(parents=True,exist_ok=False)
    s.directions()
    import fault_review as review
    groups = {}
    result = {'project':cfg['project'],'mode':'preview'}
    if not args.preview:
        path = args.audit
        if not path:
            require(cfg.get('faults'), 'No anchors: inspect --preview first')
            for f in cfg['faults']:
                n = f['name']
                require(re.fullmatch(r'[A-Za-z0-9_-]+',n) and n not in groups, 'Duplicate/invalid name')
                groups[n] = fit(s,f)
            path = export(s,out,groups)
        parsed = readback(s,path)
        if groups:
            require({n:len(r) for n,r in groups.items()}=={n:len(r) for n,r in parsed.items()},
                    'Lost sticks')
        groups = parsed
        result.update(mode='audit' if args.audit else 'fit',dat_sha256=digest(path))
        if not args.audit and cfg.get('expected_dat_sha256'):
            result['matches_reference'] = cfg['expected_dat_sha256']==result['dat_sha256']
            require(result['matches_reference'],'Replay differs from reference; inspect before import')
    result.update(review.run(s,out,groups))
    (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
