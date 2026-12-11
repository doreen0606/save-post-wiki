import re
import unicodedata

def normalize_tag(raw):
    text=unicodedata.normalize('NFKC',raw).strip().lstrip('#')
    parts=[]
    for part in text.split('/'):
        slug=re.sub(r'[^\w-]+','-',part).strip('-')
        if slug: parts.append(slug)
    tag='/'.join(parts)
    if tag and tag.isdecimal(): tag='主題-'+tag
    return tag
