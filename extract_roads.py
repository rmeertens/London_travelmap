import osmium, numpy as np, math, time
KEEP = {"motorway":0,"trunk":0,"primary":1,"secondary":1,"tertiary":2,"unclassified":3,"residential":3,"living_street":3,
        "motorway_link":0,"trunk_link":0,"primary_link":1,"secondary_link":1,"tertiary_link":2}
LAT0, LON0, R = 51.5426, -0.1236, 20500
mlat = 111320; mlon = 111320*math.cos(math.radians(LAT0))
coords=[]; offs=[0]; cls=[]
t=time.time()
fp = osmium.FileProcessor('london.osm.pbf').with_locations().with_filter(osmium.filter.KeyFilter('highway'))
for o in fp:
    if not isinstance(o, osmium.osm.Way): continue
    c = KEEP.get(o.tags.get('highway'))
    if c is None: continue
    pts=[]
    for n in o.nodes:
        if not n.location.valid(): continue
        pts.append((n.location.lon, n.location.lat))
    if len(pts) < 2: continue
    a=np.array(pts)
    d=np.hypot((a[:,1]-LAT0)*mlat,(a[:,0]-LON0)*mlon)
    if (d>R).all(): continue
    coords.extend(pts); offs.append(len(coords)); cls.append(c)
np.savez_compressed('roads.npz', coords=np.array(coords,dtype=np.float64), offs=np.array(offs,dtype=np.int64), cls=np.array(cls,dtype=np.int8))
print(len(cls),'ways',len(coords),'pts',time.time()-t,'s')
