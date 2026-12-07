"""Conservative lexical alias grouping, without merging distinct full first names."""
import re
import unicodedata

def parts(name):
 value=''.join(c for c in unicodedata.normalize('NFKD',name) if not unicodedata.combining(c)).casefold()
 if ',' in value:surname,given=value.split(',',1)
 else:
  tokens=value.split();surname=tokens[-1];given=' '.join(tokens[:-1])
 return re.sub(r'[^a-z]','',surname),re.findall(r'[a-z]+',given)

def key(name):
 surname,given=parts(name)
 return surname+':'+''.join(given)

def link_names(groups,names):
 buckets={}
 for name in names:
  surname,given=parts(name)
  if not given:continue
  buckets.setdefault((surname,given[0][0]),[]).append((name,given))
 for entries in buckets.values():
  for i,(name,given) in enumerate(entries):
   for other,other_given in entries[:i]:
    a,b=given[0],other_given[0]
    # Initials are unresolved, so conservatively join every compatible name.
    # Full first-name prefix variants (Matt/Matthew) are also conservatively joined.
    if a==b or len(a)==1 or len(b)==1 or (min(len(a),len(b))>=4 and (a.startswith(b) or b.startswith(a))):
     groups.union('author:'+key(name),'author:'+key(other))
