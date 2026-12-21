# IndomitusOS symbolic logo: shield with wings, one color, 16x16 grid.
# Run from the repo root:  python3 branding/symbolic-logo.py
# Then copy the result to hicolor/scalable/apps/ too (both copies are installed).
def mirror(pts): return [(16-x,y) for x,y in pts]
def poly(pts): return "M" + " L".join(f"{x:g},{y:g}" for x,y in pts) + " Z"
outer=[(8,1.6),(11.6,3.3),(11.6,9.0),(8,14.6),(4.4,9.0),(4.4,3.3)]
mid  =[(8,3.1),(10.3,4.2),(10.3,8.7),(8,12.4),(5.7,8.7),(5.7,4.2)]
inner=[(8,4.4),(9.3,5.1),(9.3,8.4),(8,10.4),(6.7,8.4),(6.7,5.1)]
feathers=[
 [(3.8,3.7),(0.2,1.2),(0.8,3.0),(3.8,5.2)],
 [(3.8,6.0),(0.9,4.4),(1.5,6.1),(3.8,7.4)],
 [(3.8,8.2),(1.9,7.3),(2.5,8.7),(4.2,9.7)],
]
d=[poly(outer)+" "+poly(mid), poly(inner)]
for f in feathers: d += [poly(f), poly(mirror(f))]
svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">
  <path fill="#2e3436" fill-rule="evenodd" d="{" ".join(d)}"/>
</svg>
'''
open("system_files/usr/share/icons/hicolor/symbolic/apps/indomitusos-symbolic.svg","w").write(svg)
