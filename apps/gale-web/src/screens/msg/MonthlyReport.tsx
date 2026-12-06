import { useEffect, useState } from 'react';
import { hideFreqs, hidePaths } from '../../core/paths';
import type { CoreReply } from '../../core/types';
import css from '../../frame/frame.module.css';
import { useActions, useFrame } from '../../state/context';
import { safeText } from '../rxlog/rx';
import { t, textIdOf, tt } from '../../sheet';
import { MONTHLY_KEYS } from './keys';

export function MonthlyReport() {
  const { state } = useFrame();
  return <MonthlyReportScreen key={String(state.training)} />;
}

function MonthlyReportScreen() {
  const { api, dispatch, runKey, state } = useFrame();
  const [month, setMonth] = useState('');
  const [request, setRequest] = useState<{ month?: string }>({});
  const [reply, setReply] = useState<CoreReply | null>(null);
  const [inputError, setInputError] = useState('');
  const online = state.link === 'up';

  useEffect(() => {
    if (!online) return;
    let live = true;
    void api.report_monthly(request.month).then((result) => {
      if (live) setReply(result);
    });
    return () => { live = false; };
  }, [api, online, request]);

  const read = () => {
    const value = month.trim();
    setReply(null);
    if (value && !/^\d{4}-\d{2}$/.test(value)) {
      setInputError(t('monthly-input-error'));
      return;
    }
    setInputError('');
    setRequest({ month: value || undefined });
  };

  useActions([
    { ...MONTHLY_KEYS.read, unavailable: online ? undefined : t('monthly-unavailable'), run: read },
    { ...MONTHLY_KEYS.back, run: () => dispatch({ type: 'back' }) },
  ]);

  const text = reply?.ok && typeof reply.text === 'string' ? hidePaths(hideFreqs(reply.text)) : '';
  const error = inputError || (reply && !reply.ok ? safeText(reply.error) || t('monthly-no-report') : '');
  return <section className={online ? css.screen : `${css.screen} ${css.stale}`} data-testid="screen-MONTHLY">
    <h1 data-testid="monthly-title" className={css.h1} {...tt('monthly-title')} />
    <p><label data-text-id="monthly-month-label" data-testid="monthly-month-label" className={css.fieldLabel}>{t('monthly-month-label')}{' '}
      <input data-testid="monthly-month" className={css.input} value={month} placeholder={t('monthly-month.placeholder')} size={14} autoComplete="off"
        onChange={(event) => setMonth(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter') {
            event.preventDefault();
            runKey(MONTHLY_KEYS.read.key);
          }
        }} />
    </label></p>
    {error ? <p data-testid="monthly-error" className={css.errorText} role="alert" data-text-id={textIdOf(error) ?? 'core'}>{error}</p> : !reply
      ? <p data-testid="monthly-reading" {...tt(online ? 'monthly-reading' : 'monthly-unavailable')} />
      : text
        ? <pre className={css.pane} tabIndex={0} aria-label={t('monthly-report-text.aria-label')} data-testid="monthly-report-text" data-text-id="core">{text}</pre>
        : <p data-testid="monthly-empty" className={css.errorText} role="alert" {...tt('monthly-empty')} />}
  </section>;
}
