import numpy as np
from pxr import UsdGeom,Vt,Sdf
# Start, finish, radial
timing={'PCV_suppression_chamber':(0,84,True),'PCV_bent_tube':(44,124,True),
        'Pedestal_wall':(81,123,False),'PCV_grating':(104,188,True),
        'RPV_bottom':(161,217,False),'PCV_bottom':(200,268,False)}

# Fraction of the build time spent sweeping around the axis.
ANGLE_WEIGHT = 0.68
START_ANGLE = np.arctan2(-0.8, 0.6)  # near side, seen from the camera

def sweep(part, rmin, rmax):
 # Split triangles crossing the starting ray. Each side needs its own
 # copy of the boundary, with angular phase 0 or 1 respectively.
 xy=part.xy
 c,s=np.cos(START_ANGLE),np.sin(START_ANGLE)
 y=xy[:,1]*c-xy[:,0]*s
 phase=np.arctan2(y,xy[:,0]*c+xy[:,1]*s)%(2*np.pi)/(2*np.pi)
 cut=np.ptp(phase[part.idx],axis=1)>.5
 ids=part.idx[cut]
 ns=part.n[cut]
 faces=[part.idx[~cut]]
 normals=[part.n[~cut]]
 points=[part.p]
 angles=[phase]
 radii=[part.d]
 offset=len(part.p)
 for side in (0,1):
  inside=(phase[ids]<.5) if side==0 else (phase[ids]>=.5)
  for count in (1,2):
   use=inside.sum(1)==count
   if not use.any():continue
   first=np.argmax(inside[use]==(count==1),axis=1)
   rows=np.arange(len(first))[:,None]
   cols=(first[:,None]+np.arange(3))%3
   ix=ids[use][rows,cols]
   n=ns[use][rows,cols]
   d=y[ix]
   f=(d[:,:1]/(d[:,:1]-d[:,1:]))[:,:,None]
   def cross(v):return (v[:,:1]+f*(v[:,1:]-v[:,:1])).reshape(-1,v.shape[-1])
   points.append(cross(part.p[ix]))
   radii.append(np.linalg.norm(cross(xy[ix]),axis=1))
   angles.append(np.full(2*len(ix),side))
   nc=cross(n)
   nc/=np.maximum(np.linalg.norm(nc,axis=1,keepdims=True),1e-8)
   alln=np.concatenate((n,nc.reshape(-1,2,3)),axis=1)
   indices=np.column_stack((ix,offset+np.arange(len(ix)*2).reshape(-1,2)))
   offset+=2*len(ix)
   for tri in ([[0,3,4]] if count==1 else [[3,1,2],[3,2,4]]):
    faces.append(indices[:,tri])
    normals.append(alln[:,tri])
 part.p=np.concatenate(points).astype(np.float32)
 part.idx=np.concatenate(faces).astype(np.int32)
 part.n=np.concatenate(normals).astype(np.float32)
 radial=np.clip((np.concatenate(radii)-rmin)/(rmax-rmin),0,1)
 part.d=ANGLE_WEIGHT*np.concatenate(angles)+(1-ANGLE_WEIGHT)*radial
 part.lo=part.d[part.idx].min(1)
 part.hi=part.d[part.idx].max(1)
 del part.xy

class Section:
 def __init__(self,p,radial):
  self.m=m=UsdGeom.Mesh(p)
  self.p=np.array(m.GetPointsAttr().Get())
  self.idx=np.array(m.GetFaceVertexIndicesAttr().Get()).reshape(-1,3)
  self.n=np.array(m.GetNormalsAttr().Get()).reshape(-1,3,3)
  mat=np.array(m.ComputeLocalToWorldTransform(0))
  w=self.p@mat[:3,:3]+mat[3,:3]
  if radial:self.xy=w[:,:2]
  self.d=np.linalg.norm(w[:,:2],axis=1) if radial else w[:,2]
  d=self.d[self.idx]
  self.lo=d.min(1)
  self.hi=d.max(1)
  for key in ['primvars:st','primvars:st:indices']:
   p.GetAttribute(key).Block()
  self.visible=m.GetVisibilityAttr()
  self.visible.Set('invisible')
 def draw(self,t):
  m=self.m
  if t<=self.lo.min():return
  # Fully exposed triangles retain their original indices and corner normals.
  full=self.hi<=t
  faces=[self.idx[full]]
  norms=[self.n[full]]
  pts=[self.p]
  offset=len(self.p)
  mask=(self.lo<t)&~full
  ids=self.idx[mask]
  inside=self.d[ids]<=t
  for k in (1,2):
   use=inside.sum(1)==k
   if not use.any():continue
   # Rotate the lone inside or outside vertex to the first corner.
   first=np.argmax(inside[use]==(k==1),axis=1)
   rows=np.arange(len(first))[:,None]
   cols=(first[:,None]+np.arange(3))%3
   ix=ids[use][rows,cols]
   n=self.n[mask][use][rows,cols]
   d=self.d[ix]
   f=((t-d[:,:1])/(d[:,1:]-d[:,:1]))[:,:,None]
   def intersect(v):return v[:,:1]+f*(v[:,1:]-v[:,:1])
   pts.append(intersect(self.p[ix]).reshape(-1,3))
   normals=intersect(n)
   normals/=np.maximum(np.linalg.norm(normals,axis=2,keepdims=True),1e-8)
   indices=np.column_stack((ix,offset+np.arange(len(ix)*2).reshape(-1,2)))
   offset+=len(ix)*2
   alln=np.concatenate((n,normals),axis=1)
   for tri in ([[0,3,4]] if k==1 else [[3,1,2],[3,2,4]]):
    faces.append(indices[:,tri])
    norms.append(alln[:,tri])
  ids=np.concatenate(faces).ravel()
  def vec(a):return Vt.Vec3fArray.FromNumpy(np.ascontiguousarray(np.concatenate(a).reshape(-1,3),dtype=np.float32))
  m.GetPointsAttr().Set(vec(pts))
  m.GetFaceVertexIndicesAttr().Set(Vt.IntArray.FromNumpy(ids.astype(np.int32)))
  m.GetFaceVertexCountsAttr().Set(Vt.IntArray.FromNumpy(np.full(len(ids)//3,3,np.int32)))
  m.GetNormalsAttr().Set(vec(norms))
  self.visible.Set('inherited')

def prepare(stage):
 groups=[]
 for prefix,(start,end,radial) in timing.items():
  parts=[Section(p,radial) for p in stage.Traverse() if p.GetName().startswith(prefix+'_') and p.IsA(UsdGeom.Mesh)]
  lo=min(q.lo.min() for q in parts)
  hi=max(q.hi.max() for q in parts)
  if radial:
   for q in parts:sweep(q,lo,hi)
   lo,hi=0.,1.
  print(prefix,len(parts),lo,hi,flush=True)
  groups.append((parts,start,end,lo,hi))
 return groups

def grow(groups,i):
 with Sdf.ChangeBlock():
  for parts,start,end,lo,hi in groups:
   if start<i<=end:
    x=(i-start)/(end-start)
    t=lo+(hi-lo)*x*x*(3-2*x) if i<end else hi+1e-6
    for part in parts:part.draw(t)
