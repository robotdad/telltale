import re
import urllib.request

for url in ['https://llds.ling-phil.ox.ac.uk/llds/xmlui/handle/20.500.14106/2554',
            'https://ota.bodleian.ox.ac.uk/repository/xmlui/handle/20.500.12024/2554']:
    try:
        with urllib.request.urlopen(url,timeout=20) as response:
            text=response.read(1500000).decode('utf-8','replace')
        print(url,[(x) for x in re.findall(r'href=[\"\x27]([^\"\x27]+)',text)
                   if any(k in x.lower() for k in ['bitstream','download','zip','tgz'])][:20],flush=True)
    except Exception as error:print(url,type(error).__name__,str(error),flush=True)
