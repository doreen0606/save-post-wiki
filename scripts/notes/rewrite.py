"""What the reader wants changed in a note, collected before `spw rewrite` drafts it again."""
from scripts.i18n import tr
from scripts.models import menu
from scripts.notes.writing import groups
from scripts.storage.library import passed
from scripts.ui import ask

GO, LEAVE = ':go', ':leave'


def note_topics(lib):
    """Notes in the order the dashboard numbers them."""
    return list(groups(lib, examples=False))


def topic_for(lib, number):
    topics = note_topics(lib)
    if not 1 <= number <= len(topics):
        raise ValueError(tr('沒有第 {number} 篇筆記。筆記編號在驗收頁的「筆記」表格；也可以直接執行 spw rewrite，從清單選擇。', number=number))
    return topics[number - 1]


def add_feedback(lib, topic, comment, keep=False):
    """Store one change request; without keep it applies to the next rewrite only."""
    key = 'writing_feedback' if keep else 'one_time_feedback'
    feedback = lib.get(key, {})
    feedback.setdefault(topic, []).append(comment)
    with lib.db:
        lib.put(key, feedback)
        lib.put('draft_pending', True)
        lib.audit('writing_feedback', {'topic': topic, 'comment': comment, 'persistent': keep})


def note_label(number, topic, grade, requests):
    state = tr('尚無草稿') if not grade else tr('{0} 分', sum(grade['scores'])) + ('' if passed(grade) else tr('，未通過'))
    return tr('{number}. {topic}｜{state}', number=number, topic=topic, state=state) + (tr('｜✎ {requests} 則新意見', requests=requests) if requests else '')


def collect(lib):
    """Pick notes and type what to change in each; False when the reader leaves without rewriting."""
    grades = lib.get('preview', {}).get('grades', {})
    added, cursor = {}, GO
    while True:
        start = tr('開始重寫（{0} 篇有新意見）', len(added)) if added else tr('開始重寫：有變動或未通過評分的筆記')
        options = [(GO, start)]
        options += [(topic, note_label(number, topic, grades.get(topic), added.get(topic, 0)))
                    for number, topic in enumerate(note_topics(lib), 1)]
        options.append((LEAVE, tr('離開，不重寫')))
        choice = menu.select(tr('選擇要修改的筆記，或直接開始重寫'), options, cursor)
        if choice in (None, LEAVE):
            return False
        if choice == GO:
            return True
        comment = ask(tr('「{choice}」要怎麼改？', choice=choice), when_empty=tr('取消，回到清單'))
        if comment:
            scope = menu.select(tr('這則意見要用多久'), [('once', tr('只用在這次重寫')), ('keep', tr('之後每次重寫都套用'))], 'once')
            add_feedback(lib, choice, comment, keep=scope == 'keep')
            added[choice] = added.get(choice, 0) + 1
        cursor = choice
