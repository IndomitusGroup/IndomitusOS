# Generates the IndomitusOS Fastfetch logo (system_files/usr/share/indomitusos/fastfetch/indomitusos.txt).
# Each row is the left half of the logo; the right half is its mirror image.
# L = wing feather (left), # = shield green, anything else = outline.
# Run from the repo root:  python3 branding/fastfetch-logo.py
import sys
C=24
def row(*parts):
    r=[' ']*(C+1)
    for col,s in parts:
        for i,ch in enumerate(s):
            if col+i<=C: r[col+i]=ch
    return ''.join(r)
L=lambda c,n:(c,'L'*n)
G=lambda c,n:(c,'#'*n)
LEFT=[
 row(L(0,3)),
 row(L(1,6),(21,"_.-^")),
 row(L(2,8),(17,".-'"),G(20,5)),
 row(L(0,2),L(4,8),(13,".-'"),G(16,9)),
 row(L(1,4),L(7,6),(14,'|'),G(15,6),(21,"_.-^")),
 row(L(2,6),L(10,3),(14,'|'),G(15,5),(20,'/'),G(21,4)),
 row(L(3,7),L(12,1),(14,'|'),G(15,5),(20,'|'),G(21,4)),
 row(L(0,3),L(6,7),(14,'|'),G(15,5),(20,'|'),G(21,4)),
 row(L(1,6),L(9,4),(14,'\\'),G(15,6),(21,'\\'),G(22,3)),
 row(L(3,7),L(12,1),(15,'\\'),G(16,6),(22,'\\'),G(23,2)),
 row(L(6,7),(16,'\\'),G(17,6),(23,'\\'),G(24,1)),
 row(L(9,6),(17,'\\'),G(18,6),(24,'V')),
 # Lower half: the outer outline keeps converging, without a break, to a
 # single point, so the shield reads as one piece. Inside it, the chevron
 # under the inner shield. Two columns per row here keeps the tip short.
 row(L(12,3),(18,'\\'),G(19,3),(22,'\\'),G(23,2)),
 row((20,'\\'),G(21,2),(23,'\\'),G(24,1)),
 row((22,'\\'),G(23,1),(24,'V')),
 row((23,'\\'),(24,'_')),
]
M={'/':'\\','\\':'/','L':'R','R':'L','(':')',')':'('}
rows=[]
for l in LEFT:
    right=''.join(M.get(ch,ch) for ch in reversed(l[:C]))
    rows.append((l+right).rstrip())
plain='\n'.join(r.replace('L','\\').replace('R','/') for r in rows)
print(plain)
out=[]
for r in rows:
    s=''; cur=None
    for ch in r:
        if ch in 'LR': col,c2='2','\\' if ch=='L' else '/'
        elif ch=='#': col,c2='1','#'
        elif ch==' ': col,c2=None,' '
        else: col,c2='3',ch
        if col and col!=cur: s+='$'+col; cur=col
        s+=c2
    out.append(s)
open('system_files/usr/share/indomitusos/fastfetch/indomitusos.txt','w').write('\n'.join(out)+'\n')

