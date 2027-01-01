import { useTranslation } from 'react-i18next';
import type { OfficeUsageReport } from '../../shared/api/agent-office';
import { translateRoomName } from './officeI18n';

interface OfficeUsagePanelProps {
  readonly report: OfficeUsageReport | null;
  readonly days: number;
  readonly onChangeDays: (days: number) => void;
  readonly loading: boolean;
}

const PERIOD_OPTIONS = [7, 30, 90] as const;

export function OfficeUsagePanel({
  report,
  days,
  onChangeDays,
  loading,
}: OfficeUsagePanelProps) {
  const { t } = useTranslation();

  return (
    <section className="gnosi-office-sidebar" aria-label={t('office.usage_title', 'AI Spend & Subscription ROI')}>
      <div className="gnosi-office-header">
        <h2 className="gnosi-office-panel-title">
          {t('office.usage_title', 'AI Spend & Subscription ROI')}
        </h2>
        <div className="gnosi-office-mode-tabs" role="group" aria-label={t('office.usage_period', 'Time period')}>
          {PERIOD_OPTIONS.map((option) => (
            <button
              key={option}
              type="button"
              className="gnosi-office-tab"
              data-active={days === option}
              onClick={() => onChangeDays(option)}
            >
              {t('office.usage_days', '{{days}} days', { days: option })}
            </button>
          ))}
        </div>
      </div>

      {loading && !report ? (
        <div className="gnosi-office-panel">{t('common.loading', 'Loading...')}</div>
      ) : null}

      {report ? (
        <>
          <div className="gnosi-office-usage-kpis">
            <div className="gnosi-office-kpi">
              <span className="gnosi-office-kpi-label">{t('office.usage_actual_cost', 'Actual API spend')}</span>
              <span className="gnosi-office-kpi-value">${report.total_cost_usd.toFixed(2)}</span>
            </div>
            <div className="gnosi-office-kpi">
              <span className="gnosi-office-kpi-label">{t('office.usage_api_equiv', 'API-equivalent value')}</span>
              <span className="gnosi-office-kpi-value">${report.total_api_equivalent_cost_usd.toFixed(2)}</span>
            </div>
            <div className="gnosi-office-kpi">
              <span className="gnosi-office-kpi-label">{t('office.usage_total_tokens', 'Total tokens')}</span>
              <span className="gnosi-office-kpi-value">{report.total_tokens.toLocaleString()}</span>
            </div>
          </div>

          <div className="gnosi-office-panel">
            <h3 className="gnosi-office-panel-title">{t('office.usage_by_department', 'Spend by department')}</h3>
            <div className="gnosi-office-list">
              {report.departments.map((dept) => (
                <div key={dept.department_id} className="gnosi-office-list-item" style={{ flexDirection: 'column', alignItems: 'stretch' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: '0.5rem' }}>
                    <strong>{translateRoomName(dept.department_id, dept.name, t)}</strong>
                    <span>
                      ${dept.api_equivalent_cost_usd.toFixed(2)} ({dept.share_pct}%) · {dept.calls}{' '}
                      {t('office.usage_calls', 'calls')}
                    </span>
                  </div>
                  <div className="gnosi-office-bar-track" aria-hidden="true">
                    <div className="gnosi-office-bar-fill" style={{ width: `${Math.min(100, Math.max(2, dept.share_pct))}%` }} />
                  </div>
                </div>
              ))}
            </div>
          </div>

          {report.subscription_roi.length > 0 ? (
            <div className="gnosi-office-panel">
              <h3 className="gnosi-office-panel-title">{t('office.usage_subscription_roi', 'Subscription ROI')}</h3>
              <div className="gnosi-office-list">
                {report.subscription_roi.map((sub) => (
                  <div key={sub.provider} className="gnosi-office-list-item">
                    <div>
                      <strong>{sub.provider}</strong>
                      <div style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
                        {t('office.usage_sub_detail', 'Plan: ${{fee}}/mo · API eq: ${{equiv}}', {
                          fee: sub.monthly_fee_usd.toFixed(2),
                          equiv: sub.api_equivalent_cost_usd.toFixed(2),
                        })}
                      </div>
                    </div>
                    <strong>
                      {sub.net_savings_usd >= 0 ? '+' : ''}${sub.net_savings_usd.toFixed(2)}
                    </strong>
                  </div>
                ))}
              </div>
            </div>
          ) : null}

          {report.users.length > 0 ? (
            <div className="gnosi-office-panel">
              <h3 className="gnosi-office-panel-title">{t('office.usage_by_member', 'Workspace members')}</h3>
              <div className="gnosi-office-list">
                {report.users.map((member) => (
                  <div key={member.user_id} className="gnosi-office-list-item">
                    <span>{member.user_id}</span>
                    <span>
                      ${member.api_equivalent_cost_usd.toFixed(2)} · {member.calls} {t('office.usage_calls', 'calls')}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
