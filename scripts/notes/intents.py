"""Why a reader saves a post. The writer receives the guidance file for each intent in its request."""
INTENTS = ('學習', '靈感', '工具', '資源')
HINTS = {'學習': '別人的做法或觀點，查證後吸收', '靈感': '創作參考、經歷和感受',
         '工具': '想安裝或試用', '資源': '清單、課程，需要時查'}
TEMPLATES = {'學習': 'skills/write-topic-note/intents/learning.md',
             '靈感': 'skills/write-topic-note/intents/inspiration.md',
             '工具': 'skills/write-topic-note/intents/tool.md',
             '資源': 'skills/write-topic-note/intents/resource.md'}
