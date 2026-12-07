import osmium, shapely.wkb, numpy as np, math, json, time
from shapely import contains_xy
t=time.time()
wkb = osmium.geom.WKBFactory()
polys = {}
fp = osmium.FileProcessor('london.osm.pbf').with_areas(osmium.filter.TagFilter(('boundary','administrative'))).with_filter(osmium.filter.EntityFilter(osmium.osm.AREA))
for a in fp:
    if not a.is_area(): continue
    gss = a.tags.get('ref:gss','')
    if gss.startswith('E09'):
        try: polys[gss] = (a.tags.get('name'), shapely.wkb.loads(wkb.create_multipolygon(a), hex=True))
        except Exception as e: print('fail', gss, e)
print(len(polys), 'boroughs', time.time()-t)
LAT0, LON0 = 51.5426, -0.1236; R=21000; STEP=100
mlat=111320; mlon=111320*math.cos(math.radians(LAT0))
xs=np.arange(-R,R+1,STEP); ys=np.arange(-R,R+1,STEP)
X,Y=np.meshgrid(xs,ys); LON=LON0+X/mlon; LAT=LAT0+Y/mlat
idx=np.full(X.shape,-1,np.int16); codes=sorted(polys)
for i,c in enumerate(codes):
    idx[contains_xy(polys[c][1], LON, LAT)] = i
np.savez_compressed('borough_raster.npz', idx=idx, codes=np.array(codes), names=np.array([polys[c][0] for c in codes]), R=R, STEP=STEP)
print((idx>=0).mean(), time.time()-t)
