"""Audit line intersections from the rounded SMI text file and draw QC images."""
import csv
from contextlib import ExitStack
import numpy as np
from scipy import ndimage as nd
from PIL import Image, ImageDraw, ImageFont

PALETTE = ['#cf1742','#007acc','#008451','#9839c6','#b24b00','#886000','#0b557a','#bb1663']


def font(size):
    for path in ['msyh.ttc','DejaVuSans.ttf']:
        try:
            return ImageFont.truetype(path,size)
        except OSError:
            pass
    return ImageFont.load_default()


def hits(points,field):
    """Exact for a piecewise linear horizon. Split every segment at trace boundaries."""
    found = []
    gap = coincident = False
    for (u,z),(v,t) in zip(points,points[1:]):
        bounds = np.arange(np.floor(min(u,v))+1,np.ceil(max(u,v)))
        f = np.r_[0.,np.sort((bounds-u)/(v-u)) if v!=u else [],1.]
        pos = u+f*(v-u)
        pos[1:-1] = np.rint(pos[1:-1])
        times = z+f*(t-z)
        delta = times-np.interp(pos,np.arange(len(field)),field)
        gap |= not np.isfinite(delta).all()
        for k,(left,right) in enumerate(zip(delta,delta[1:])):
            if not np.isfinite(left+right) or left*right>0:
                continue
            if left==right:
                coincident = True
                continue
            r = left/(left-right)
            point = (pos[k]+r*(pos[k+1]-pos[k]),times[k]+r*(times[k+1]-times[k]))
            if not found or not np.allclose(found[-1],point,atol=1e-6,rtol=0):
                found.append(point)
    return found,gap,coincident


def audit(s,out,groups):
    p = 'LT'.index(s.cfg['primary'])
    status = {f['name']:f['status'] for f in s.cfg.get('faults',[])}
    tracks = {h:{} for h in s.horizons}
    errors,counts,unpaired = [],{},0
    with ExitStack() as stack:
        def table(name,header):
            fp = stack.enter_context((out/name).open('x',encoding='utf-8-sig',newline=''))
            writer = csv.writer(fp)
            writer.writerow(header.split())
            return writer
        hw = table('crossings.csv','断层 状态 棒序 来源 方向 线号 层位 交点数 几何关系 存在缺值 交点L 交点T 时间ms 最小时间ms 最大时间ms 交点距最近棒端ms')
        tw = table('ties.csv','断层 主测线 联络线 主方向时间ms 求交棒时间ms 绝对差ms')
        pw = table('points.csv','断层 棒序 方向 线号 L T 时间ms X米 Y米 起止码')
        for name,rods in groups.items():
            primary = {}
            count = {'T':0,'L':0,'status':status.get(name,'unclassified'),
                     'primary_hits':dict.fromkeys(s.horizons,0)}
            counts[name] = count
            for n,(axis,line,pts) in enumerate(rods,1):
                q = 'LT'.index(axis)
                j = line-s.origin[q]
                count[axis]+=1
                if p==q:
                    if j in primary:
                        raise ValueError(f'Duplicate primary line in {name}; use separate branch names')
                    primary[j]=pts
                for k,pt in enumerate(pts):
                    flag = 1 if k==0 else 3 if k==len(pts)-1 else 2
                    pw.writerow([name,n,axis,line,*np.round(s.origin+pt[:2],5),pt[2],
                                 *np.round(s.xy+pt[:2]@s.mat,3),flag])
                for label,arr in s.horizons.items():
                    field = arr[j] if q==0 else arr[:,j]
                    found,gap,overlap = hits(pts[:,[1-q,2]],field)
                    if p==q and found:
                        count['primary_hits'][label]+=1
                        if len(found)==1 and not overlap and not gap:
                            loc=found[0][0]
                            tracks[label].setdefault(name,{})[j]=(j,loc) if q==0 else (loc,j)
                    relation = ('重合段需复核' if overlap else '多交点' if len(found)>1
                                else '相交或接触' if found else '资料不足' if gap else '未相交')
                    base=[name,count['status'],n,'拟合方向' if p==q else '正交方向',
                          axis,line,label,len(found),relation,int(gap)]
                    if not found:
                        hw.writerow(base+['','','',pts[:,2].min(),pts[:,2].max(),''])
                    for pos,z in found:
                        ij = (j,pos) if q==0 else (pos,j)
                        hw.writerow(base+[*np.round(s.origin+ij,4),round(z,4),pts[:,2].min(),pts[:,2].max(),
                                         round(min(abs(z-pts[0,2]),abs(z-pts[-1,2])),4)])
            for axis,line,pts in rods:
                if axis==s.cfg['primary']:
                    continue
                if not np.all(np.diff(pts[:,p])>0):
                    raise ValueError('Expected ordered orthogonal stick')
                for index in range(s.start[p],s.shape[p],s.step[p]):
                    if pts[0,p]-.001<=index<=pts[-1,p]+.001 and index not in primary:
                        unpaired+=1
                for j,v in primary.items():
                    if not pts[0,p]-.001<=j<=pts[-1,p]+.001:
                        continue
                    loc = line-s.origin[1-p]
                    if not v[:,1-p].min()-.001<=loc<=v[:,1-p].max()+.001:
                        unpaired+=1
                        continue
                    a=v[np.argsort(v[:,1-p])]
                    if np.any(np.diff(a[:,1-p])<=0):
                        raise ValueError('Ambiguous dip on primary stick')
                    z=np.interp(loc,a[:,1-p],a[:,2])
                    t=np.interp(j,pts[:,p],pts[:,2])
                    errors.append(abs(z-t))
                    ij=(j,loc) if p==0 else (loc,j)
                    tw.writerow([name,*(s.origin+ij),round(z,6),round(t,6),round(errors[-1],6)])
    return tracks,dict(faults=counts,total=sum(map(len,groups.values())),ties=len(errors),
                       unpaired=unpaired,max_abs_ms=max(errors,default=None))


def slice_image(s,H):
    valid=np.isfinite(H)
    weight=nd.gaussian_filter(valid.astype(float),1.8)
    q=nd.gaussian_filter(np.where(valid,H,0.),1.8)/np.maximum(weight,1e-8)
    q=np.where(valid,H,q)
    k=np.rint((q-s.begin)/s.dt).astype(int)
    band=np.unique(np.rint(np.linspace(-24,24,9)/s.dt).astype(int))
    keep=(weight>.015)&(k+band.min()>=0)&(k+band.max()<s.c.shape[2])
    if not np.any(keep):
        raise ValueError('No supported horizon window for slice')
    i,j=np.where(keep)
    v=np.mean([s.c[i,j,k[i,j]+r] for r in band],axis=0)
    # Directional differences live between traces. Use the lower-index grid cell.
    dl,dt=(s.d1.transpose(1,0,2),s.d0.transpose(1,0,2)) if s.swap else (s.d0,s.d1)
    def avg(d):
        a,b=np.minimum(i,d.shape[0]-1),np.minimum(j,d.shape[1]-1)
        return np.mean([d[a,b,k[i,j]+r] for r in band],axis=0)
    score=np.zeros(H.shape)
    score[i,j]=np.clip((s.ref-.001-v)*1500,0,140)+.68*avg(dl)+.82*avg(dt)
    v=-(nd.gaussian_filter(score,(.65,1.2))/np.maximum(nd.gaussian_filter(keep.astype(float),(.65,1.2)),1e-8))[i,j]
    low,high=np.percentile(v,[1,98])
    pix=np.full(H.shape,178,np.uint8)
    pix[keep]=np.clip(15+233*(v-low)/max(high-low,1.e-6),15,248)
    return Image.fromarray(pix[::-1]),low,high


def render(s,out,groups,tracks):
    colors={n:PALETTE[k%len(PALETTE)] for k,n in enumerate(groups)}
    candidates={f['name'] for f in s.cfg.get('faults',[]) if f['status']=='candidate'}
    p = 'LT'.index(s.cfg['primary'])
    for number,(label,H) in enumerate(s.horizons.items(),1):
        im,low,high=slice_image(s,H)
        height=round(np.clip(950*(H.shape[0]-1)*np.linalg.norm(s.mat[0])/
                             ((H.shape[1]-1)*np.linalg.norm(s.mat[1])),420,1550))
        canvas=Image.new('RGB',(1140,height+246+36*((len(groups)+4)//5)),'white')
        canvas.paste(im.resize((950,height)),(115,125))
        dr=ImageDraw.Draw(canvas)
        dr.text((24,15),f"{s.cfg['project']}   /   {label}    ±24 ms", '#143553',font(28))
        dr.text((24,63),f"Fault score   dark {-low:.1f}   light {-high:.1f}     Grid view   L ↑   T →     * candidate",'#334e68',font(19))
        def xy(i,j):
            return 115+950*(j+.5)/H.shape[1],125+height*(1-(i+.5)/H.shape[0])
        for i in np.linspace(0,H.shape[0]-1,9,dtype=int):
            dr.text((102,xy(i,0)[1]),'L'+str(s.origin[0]+i),'black',font(17),anchor='rm')
        for j in np.linspace(0,H.shape[1]-1,9,dtype=int):
            dr.text((xy(0,j)[0],height+137),'T'+str(s.origin[1]+j),'black',font(17),anchor='ma')
        for k,(name,color) in enumerate(colors.items()):
            dr.text((35+k%5*220,height+187+k//5*36),name+(' *' if name in candidates else ''),color,font(20))
            m=tracks[label].get(name,{})
            for j,ij in m.items():
                x,y=xy(*ij)
                if j-s.step[p] in m:
                    line=(xy(*m[j-s.step[p]]),(x,y))
                    dr.line(line,'white',6)
                    dr.line(line,color,3)
                dr.ellipse((x-2,y-2,x+2,y+2),fill=color)
        canvas.save(out/f'map_{number:02d}.png')
    for section in dict.fromkeys(s.cfg.get('sections',[])):
        axis=section[0]
        line=int(section[1:])
        q='LT'.index(axis)
        j=line-s.origin[q]
        if not 0<=j<s.shape[q]:
            raise ValueError(f'Invalid section {section}')
        v=(s.a[j] if q==0 else s.a[:,j]).T.astype(float)
        scale=max(np.percentile(abs(v),93),1.e-9)
        v=np.clip(v/scale,-1,1)
        rgb=np.stack([242-232*np.maximum(v,0),242-232*abs(v),242-232*abs(v)],axis=-1)
        canvas=Image.new('RGB',(1640,985),'white')
        canvas.paste(Image.fromarray(rgb.astype(np.uint8)).resize((1470,780)),(110,100))
        dr=ImageDraw.Draw(canvas)
        dr.text((26,15),f"{s.cfg['project']}   {axis}{line}   |   ms   |   black = positive   |   * candidate",'#193c56',font(23))
        def point(i,z):
            return (110+1470*(i+.5)/v.shape[1],100+780*((z-s.begin)/s.dt+.5)/v.shape[0])
        for k in np.linspace(0,v.shape[1]-1,11,dtype=int):
            dr.text((point(k,0)[0],83),'LT'[1-q]+str(k+s.origin[1-q]),'black',font(17),anchor='ms')
        for z in np.linspace(s.begin,s.end,11):
            dr.text((100,point(0,z)[1]),f'{z:g}','black',font(16),anchor='rm')
        for k,(label,H) in enumerate(s.horizons.items()):
            field=H[j] if q==0 else H[:,j]
            color=('#00f95a','#ff40af','#ffd828')[k%3]
            dr.text((110+k*250,905),label,color,font(23),stroke_width=1,stroke_fill='#173344')
            for i,z in enumerate(field):
                if s.begin<=z<=s.end:
                    x,y=point(i,z)
                    dr.line((x-1,y,x+1,y),color,3)
        for name,rods in groups.items():
            for ax,l,pts in rods:
                if (ax,l)!=(axis,line):
                    continue
                path=[point(pt[1-q],pt[2]) for pt in pts]
                dr.line(path,'white',6)
                dr.line(path,colors[name],3)
                x,y=min(path,key=lambda a:a[1])
                dr.text((x,y),name+(' *' if name in candidates else ''),colors[name],font(17),
                        stroke_width=2,stroke_fill='white',anchor='ms')
        canvas.save(out/f'{axis}{line}.png')


def run(s,out,groups):
    tracks,summary=audit(s,out,groups)
    render(s,out,groups,tracks)
    return summary
