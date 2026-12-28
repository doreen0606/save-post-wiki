"""Turn provider and reply failures into a reason and a next step a reader can act on."""
from scripts.i18n import tr

COMMAND = 'spw'
# Parts of provider errors that end every later request too, so a run stops instead of repeating them.
BLOCKING = ('Install the', 'Sign in', 'Select a supported effort', 'account access', 'model identifier', 'quota')
# Parts of provider errors that a second attempt often clears. Timeouts are left out: another try could take minutes.
PASSING = ('unreadable response', 'items array', 'Invalid stage output', 'connection', 'exited with status')


def explain(stage, route, error, retry=None):
    """Return (reason, fix) for an error raised while calling a stage's model."""
    provider, _, effort = route
    change = f"{COMMAND} models set {stage} {provider} {tr('<模型 ID>')} <effort>"
    again = tr('再執行：{retry}', retry=retry) if retry else tr('再重新執行剛才的指令')
    table = [
        ('Install the', tr('找不到 {provider} CLI', provider=provider), tr('安裝並登入 {provider} CLI，{again}', provider=provider, again=again)),
        ('Sign in', tr('{provider} CLI 尚未登入', provider=provider), tr('登入 {provider} CLI，{again}', provider=provider, again=again)),
        ('Select a supported effort', tr('不支援推理強度 {effort}', effort=effort), tr('換一個 effort：{change}', change=change)),
        ('account access', tr('帳號無法使用此模型'), tr('換一個模型：{change}', change=change)),
        ('model identifier', tr('帳號無法使用此模型，或模型 ID 不正確'), tr('換一個模型：{change}', change=change)),
        ('quota', tr('額度不足或達到速率限制'), tr('稍後{again}', again=again)),
        ('connection', tr('網路連線失敗'), tr('確認連線後{again}', again=again)),
        ('timed out', tr('等候逾時'), tr('稍後{again}，或換較低的 effort：{change}', again=again, change=change)),
        ('different model', tr('服務回報的模型與設定不同'), tr('確認模型 ID：{change}', change=change)),
        ('Could not run', tr('無法執行 {provider} CLI', provider=provider), tr('確認安裝與權限，{again}', again=again)),
        ('unreadable response', tr('模型的回應無法讀取'), tr('通常重試就會成功，{again}；一直失敗時換一個模型：{change}', again=again, change=change)),
        ('items array', tr('模型的回應不是要求的 JSON 格式'), tr('通常重試就會成功，{again}；一直失敗時換一個模型：{change}', again=again, change=change)),
        ('Invalid stage output', tr('模型的回應內容不符要求'), tr('通常重試就會成功，{again}；一直失敗時換一個模型：{change}', again=again, change=change)),
    ]
    for key, reason, fix in table:
        if key in error:
            return reason, fix
    return tr('{provider} 執行失敗', provider=provider), tr('確認 {provider} CLI 可正常使用後，{again}', provider=provider, again=again)


class StageFailure(RuntimeError):
    """A model stage failed; the message says which stage, for what, why and what to do."""

    def __init__(self, message, error=''):
        super().__init__(message)
        self.blocking = any(part in error for part in BLOCKING)
        self.passing = any(part in error for part in PASSING)


def stage_failure(stage, route, subject, error, saved=None):
    from scripts.models.usage import STAGES
    reason, fix = explain(stage, route, error)
    lines = [tr('{0}失敗（{subject}）：{reason}。', STAGES.get(stage, stage), subject=subject, reason=reason), f'→ {fix}']
    if saved:
        lines.append(tr('模型的原始回應已存到：{saved}', saved=saved))
    return StageFailure('\n'.join(lines), error)
