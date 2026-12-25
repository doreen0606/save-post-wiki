"""Why a reader saves a post. The writer receives the guidance file for each intent in its request."""
import argparse

from scripts.i18n import Labels, listing, tr

# These values are stored in workspaces and exchanged with the models; `tr()` gives the name to display.
INTENTS = ('學習', '靈感', '工具', '資源')
HINTS = Labels({'學習': '別人的做法或觀點，查證後吸收', '靈感': '創作參考、經歷和感受',
         '工具': '想安裝或試用', '資源': '清單、課程，需要時查'})
TEMPLATES = {'學習': 'skills/write-topic-note/intents/learning.md',
             '靈感': 'skills/write-topic-note/intents/inspiration.md',
             '工具': 'skills/write-topic-note/intents/tool.md',
             '資源': 'skills/write-topic-note/intents/resource.md'}


def parse_intent(text):
    """The stored intent for a typed name, in either interface language."""
    from scripts.locales.en import MESSAGES
    for intent in INTENTS:
        if text.strip().casefold() in (intent, MESSAGES[intent].casefold()):
            return intent
    raise argparse.ArgumentTypeError(tr('不接受「{text}」，可選：{0}', listing(map(tr, INTENTS)), text=text))
