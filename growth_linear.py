import numpy as np
from pxr import UsdGeom,Vt,Sdf
# Start, finish, radial
timing={'PCV_suppression_chamber':(4,53,True),'PCV_bent_tube':(32,78,True),
        'Pedestal_wall':(52,94,False),'PCV_grating':(78,124,True),
        'RPV_bottom':(108,164,False),'PCV_bottom':(144,212,False)}

class Section:
 def __init__(self,p,radial):
  self.m=m=UsdGeom.Mesh(p)
  self.p=np.array(m.GetPointsAttr().Get())
  self.idx=np.array(m.GetFaceVertexIndicesAttr().Get()).reshape(-1,3)
  self.n=np.array(m.GetNormalsAttr().Get()).reshape(-1,3,3)
  mat=np.array(m.ComputeLocalToWorldTransform(0))
  w=self.p@mat[:3,:3]+mat[3,:3]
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
