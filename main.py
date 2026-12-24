import re,sys,json
from collections import Counter
def analyze(text): return dict(Counter(re.findall(r'\b(?:ERROR|WARN|INFO|DEBUG|CRITICAL)\b',text.upper())))
if __name__=='__main__': print(json.dumps(analyze(open(sys.argv[1],encoding='utf-8').read()),indent=2))
