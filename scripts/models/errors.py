"""Turn provider and reply failures into a reason and a next step a reader can act on."""
COMMAND = 'spw'


def explain(stage, route, error, retry=None):
    """Return (reason, fix) for an error raised while calling a stage's model."""
    provider, _, effort = route
    change = f'{COMMAND} models set {stage} {provider} <模型 ID> <effort>'
    again = f'再執行：{retry}' if retry else '再重新執行剛才的指令'
    table = [
        ('Install the', f'找不到 {provider} CLI', f'安裝並登入 {provider} CLI，{again}'),
        ('Sign in', f'{provider} CLI 尚未登入', f'登入 {provider} CLI，{again}'),
        ('Select a supported effort', f'不支援推理強度 {effort}', f'換一個 effort：{change}'),
        ('account access', '帳號無法使用此模型', f'換一個模型：{change}'),
        ('model identifier', '帳號無法使用此模型，或模型 ID 不正確', f'換一個模型：{change}'),
        ('quota', '額度不足或達到速率限制', f'稍後{again}'),
        ('connection', '網路連線失敗', f'確認連線後{again}'),
        ('timed out', '等候逾時', f'稍後{again}，或換較低的 effort：{change}'),
        ('different model', '服務回報的模型與設定不同', f'確認模型 ID：{change}'),
        ('Could not run', f'無法執行 {provider} CLI', f'確認安裝與權限，{again}'),
        ('unreadable response', '模型的回應無法讀取', f'通常重試就會成功，{again}；一直失敗時換一個模型：{change}'),
        ('items array', '模型的回應不是要求的 JSON 格式', f'通常重試就會成功，{again}；一直失敗時換一個模型：{change}'),
        ('Invalid stage output', '模型的回應內容不符要求', f'通常重試就會成功，{again}；一直失敗時換一個模型：{change}'),
    ]
    for key, reason, fix in table:
        if key in error:
            return reason, fix
    return f'{provider} 執行失敗', f'確認 {provider} CLI 可正常使用後，{again}'


class StageFailure(RuntimeError):
    """A model stage failed; the message says which stage, for what, why and what to do."""


def stage_failure(stage, route, subject, error, saved=None):
    from scripts.models.usage import STAGES
    reason, fix = explain(stage, route, error)
    lines = [f'{STAGES.get(stage, stage)}失敗（{subject}）：{reason}。', f'→ {fix}']
    if saved:
        lines.append(f'模型的原始回應已存到：{saved}')
    return StageFailure('\n'.join(lines))
