import json, sys, subprocess, tempfile
from pathlib import Path
import numpy as np
home = Path(sys.argv[1]).resolve()
sys.path.insert(0,str(home/'scripts'))
from fault_review import hits
config = home/'references/fault-example.json'
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    root=base/'inputs'
    root.mkdir()
    l,t,z=np.indices((33,49,151))
    d=t-24-(l-16)*7/12-(z-75)*.2
    for key,v in [('amplitude',np.sin((z+(d>0)*3)*.4)),('coherence',.94-.14*np.exp(-d*d/3)),
                  ('H1',np.full((33,49),720)),('H2',np.where(l[:,:,0]==16,-9999,780))]:
        np.save(root/(key+'.npy'),v.astype('<f4'))
    def call(out,*args,err=None):
        path=base/out
        res=subprocess.run([sys.executable,'-B',home/'scripts/fault_track.py','--config',config,'--root',root,'--out',path,*args],capture_output=True,text=True,encoding='utf8')
        if err:
            assert res.returncode and err in res.stderr, res
            return
        assert res.returncode==0,res.stderr
        return json.loads((path/'summary.json').read_text(encoding='utf8'))
    assert call('preview','--preview')['total']==0
    fit=call('fit')
    print(fit)
    assert fit['ties']>0 and fit['unpaired']==0 and fit['max_abs_ms']<.01
    assert fit['faults']['DEMO_F01']['primary_hits']=={'H1':7,'H2':6}
    assert '资料不足' in (base/'fit/crossings.csv').read_text(encoding='utf8')
    audit=call('audit','--audit',base/'fit/faults.dat')
    assert dict(audit,mode='fit')==fit
    call('fit',err='already exists')
    call('inputs/out',err='outside source data')
    bad=base/'broken.dat'
    bad.write_text('\n'.join((base/'fit/faults.dat').read_text().splitlines()[:-1]))
    call('bad','--audit',bad,err='incomplete DAT')
    np.save(root/'H1.npy',np.ones((33,48),'<f4'))
    call('mismatch',err='Layout mismatch')
    p=np.array([[0.,5.],[2.,5.]])
    assert len(hits(p,[3.,6.,4.])[0])==2
    assert len(hits(p[::-1],[3.,6.,4.])[0])==2
    assert hits(p,[3.,np.nan,4.])==([],True,False)
    assert hits(p,[5.,5.,5.])==([],False,True)
    assert hits(p,[1.,1.,1.])==([],False,False)
    print('PASS: preview, rotated L-primary 4x8 fit, audit, null horizon, output guards, truncated DAT, shape, multiple/reverse/overlap/no hit')
