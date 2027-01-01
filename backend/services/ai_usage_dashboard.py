"""Filtered projections and CSV for the provider-independent usage ledger."""
from __future__ import annotations
import calendar
import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, Query
from backend.services.ai_usage_ledger import connect, decimal_cost

UsageGroup = Literal['provider', 'model', 'agent', 'operation', 'origin', 'profile', 'department', 'user', 'billing_mode']

@dataclass
class UsageQuery:
    start: date
    end: date
    timezone: str
    group_by: UsageGroup = 'model'
    provider: str = ''
    model: str = ''
    agent: str = ''
    operation: str = ''
    origin: str = ''
    profile: str = ''
    granularity: str = 'day'
    department: str = ''
    billing_mode: str = ''


def usage_query(start: date | None = None, end: date | None = None,
                timezone: str = 'UTC', group_by: UsageGroup = 'model',
                provider: str = '', model: str = '', agent: str = '',
                operation: str = '', origin: str = '', profile: str = '',
                granularity: Literal['day', 'month'] = 'day',
                department: str = '', billing_mode: str = '') -> UsageQuery:
    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, 'Invalid timezone') from None
    today = datetime.now(zone).date()
    start, end = start or today - timedelta(days=6), end or today
    if end < start or (end - start).days > 36525:
        raise HTTPException(422, 'Invalid date interval')
    return UsageQuery(start, end, timezone, group_by, provider, model, agent, operation, origin, profile, granularity, department, billing_mode)


def _dimension(row: dict[str, Any], dimension: str) -> tuple[str, str]:
    if dimension == 'model':
        key = f"{row['provider']}:{row['model_id']}"
        return key, f"{row['model_id']} · {row['provider']}"
    if dimension == 'agent':
        return row['agent_id'], row['agent_name'] or row['agent_id']
    if dimension == 'department':
        key = str(row.get('department_id') or 'direction')
        return key, key
    if dimension == 'user':
        key = str(row.get('user_id') or 'unattributed')
        return key, key
    if dimension == 'billing_mode':
        key = str(row.get('billing_mode') or 'api')
        return key, key
    key = str(row[dimension] or 'unattributed')
    return key, key


def records(query: UsageQuery, scope: Any, *, filtered: bool = True) -> tuple[list[dict[str, Any]], bool]:
    from backend.config.app_config import load_params
    personal = load_params(strict_env=False).gnosi_mode == 'personal'
    zone = ZoneInfo(query.timezone)
    start = datetime.combine(query.start, time.min, zone).timestamp()
    end = datetime.combine(query.end + timedelta(days=1), time.min, zone).timestamp()
    with connect() as db:
        condition = 'c.created>=? AND c.created<? AND c.workspace_id=?'
        params: list[Any] = [start, end, scope.workspace_id]
        if personal:
            condition = 'c.created>=? AND c.created<? AND (c.workspace_id=? OR c.workspace_id=\'\')'
        if scope.role not in {'admin', 'owner'}:
            condition += ' AND c.user_id=?'
            params.append(scope.user_id)
        rows = [
            dict(row)
            for row in db.execute(
                """SELECT c.*,
                          o.department_id AS office_department_id,
                          o.process_id AS office_process_id,
                          o.billing_mode AS office_billing_mode,
                          o.api_equivalent_cost_usd AS office_api_equivalent_cost_usd
                   FROM usage_calls c
                   LEFT JOIN usage_call_office o ON o.call_id = c.id
                   WHERE """ + condition + " ORDER BY c.created DESC, c.id DESC",
                params,
            )
        ]
        legacy = [dict(row) for row in db.execute('SELECT * FROM usage_legacy')] if personal and scope.role in {'admin', 'owner'} else []
    from backend.services.agent_office_org import department_for_agent
    for row in rows:
        dept = row.pop('office_department_id', None) or department_for_agent(row.get('agent_id', ''), row.get('operation', ''))
        row['department_id'] = dept
        row['process_id'] = row.pop('office_process_id', None) or ''
        row['billing_mode'] = row.pop('office_billing_mode', None) or (
            'subscription' if row.get('cost_source') == 'subscription'
            else ('local' if row.get('cost_source') == 'local' else 'api')
        )
        equiv = row.pop('office_api_equivalent_cost_usd', None)
        row['api_equivalent_cost_usd'] = equiv if equiv is not None else row.get('cost_usd')
    excluded = False
    for row in legacy:
        try:
            first = date.fromisoformat(row['period'] + '-01')
            last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
        except ValueError:
            continue
        if last < query.start or first > query.end:
            continue
        if first < query.start or last > query.end:
            excluded = True
            continue
        rows.append({**row, 'id': 'legacy:' + row['period'] + ':' + row['provider'] + ':' + row['model_id'],
            'created': None, 'agent_id': 'unattributed', 'agent_name': '', 'operation': 'unattributed',
            'origin': 'legacy', 'profile': 'unrated', 'duration_ms': 0, 'status': 'legacy',
            'cost_source': 'legacy', 'cached_tokens': None, 'reasoning_tokens': None, 'run_id': '',
            'department_id': 'direction', 'process_id': '', 'billing_mode': 'api',
            'api_equivalent_cost_usd': row.get('cost_usd')})
    if filtered:
        rows = [row for row in rows if all(not getattr(query, dimension) or _dimension(row, dimension)[0] == getattr(query, dimension) for dimension in ('provider','model','agent','operation','origin','profile','department','billing_mode'))]
    return rows, excluded


def currency_context() -> dict[str, Any]:
    from backend.config.app_config import load_params
    from backend.services.fx_rates import parse_currency_code, rate_info
    cfg = load_params(strict_env=False)
    return dict(rate_info(parse_currency_code((cfg.get('settings', {}) or {}).get('currency'))))


def summary(rows: list[dict[str, Any]], currency: dict[str, Any]) -> dict[str, Any]:
    known = [decimal_cost(row['cost_usd']) for row in rows if row['cost_usd'] is not None]
    total = sum((value for value in known if value is not None), Decimal(0)) if known or not rows else None
    return {'calls': sum(row['status'] != 'legacy' for row in rows),
            'input_tokens': sum(row['input_tokens'] or 0 for row in rows),
            'output_tokens': sum(row['output_tokens'] or 0 for row in rows),
            'cached_tokens': sum(row['cached_tokens'] or 0 for row in rows),
            'reasoning_tokens': sum(row['reasoning_tokens'] or 0 for row in rows),
            'cost_usd': float(total) if total is not None else None,
            'cost_ccy': float(total * Decimal(str(currency['usd_rate']))) if total is not None else None,
            'unknown_cost_calls': sum(row['cost_usd'] is None for row in rows),
            'unknown_usage_calls': sum(row['input_tokens'] is None or row['output_tokens'] is None for row in rows),
            'estimated_calls': sum(row['cost_source'] == 'estimated' for row in rows),
            'failed_calls': sum(row['status'] in {'failed','cancelled'} for row in rows),
            'legacy_records': sum(row['status'] == 'legacy' for row in rows)}


def dashboard(query: UsageQuery, scope: Any) -> dict[str, Any]:
    from backend.agent.model_router import budget_status
    currency = currency_context()
    today = datetime.now(ZoneInfo(query.timezone)).date()
    monthly_rows, _ = records(UsageQuery(today.replace(day=1), today.replace(day=calendar.monthrange(today.year, today.month)[1]), query.timezone), scope)
    rows, excluded = records(query, scope)
    all_rows, _ = records(query, scope, filtered=False)
    groups: dict[str, list[dict[str, Any]]] = {}
    labels: dict[str, str] = {}
    for row in rows:
        key, label = _dimension(row, query.group_by)
        labels[key] = label
        groups.setdefault(key, []).append(row)
    breakdown = [{'key': key, 'label': labels[key], **summary(group, currency)} for key, group in groups.items()]
    breakdown.sort(key=lambda r: (-(r['cost_usd'] or 0), -r['calls'], r['key']))
    granularity = 'month' if query.granularity == 'month' or any(r['status'] == 'legacy' for r in rows) else 'day'
    zone = ZoneInfo(query.timezone)
    bins: dict[str, dict[str, list[dict[str, Any]]]] = {}
    day = query.start
    if granularity == 'month' and rows:
        oldest = min(date.fromisoformat(row['period'] + '-01') for row in rows)
        day = max(day, oldest)
    while day <= query.end:
        key = day.strftime('%Y-%m' if granularity == 'month' else '%Y-%m-%d')
        bins.setdefault(key, {})
        if granularity == 'month':
            day = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
        else:
            day += timedelta(days=1)
    for row in rows:
        stamp = row['period'] if row['created'] is None else datetime.fromtimestamp(row['created'], zone).strftime('%Y-%m' if granularity == 'month' else '%Y-%m-%d')
        key, _ = _dimension(row, query.group_by)
        bins.setdefault(stamp, {}).setdefault(key, []).append(row)
    series = [{'date': stamp, 'groups': [{'key': key, 'label': labels[key], **summary(values, currency)} for key, values in group.items()], **summary([r for values in group.values() for r in values], currency)} for stamp, group in sorted(bins.items())]
    options = {dimension: [{'value': key, 'label': label} for key, label in sorted({_dimension(row, dimension) for row in all_rows})] for dimension in ('provider','model','agent','operation','origin','profile')}
    return {'currency': currency, 'start': query.start.isoformat(), 'end': query.end.isoformat(),
            'timezone': query.timezone, 'granularity': granularity,
            'summary': summary(rows, currency), 'groups': breakdown, 'series': series,
            'options': options, 'legacy_excluded': excluded, 'budget': budget_status(), 'budget_summary': summary(monthly_rows, currency)}


def requests(query: UsageQuery, scope: Any, page: int = 1, page_size: int = 25) -> dict[str, Any]:
    currency = currency_context()
    rows, _ = records(query, scope)
    rows = [row for row in rows if row['status'] != 'legacy']
    selected = rows[(page-1)*page_size:page*page_size]
    return {'total': len(rows), 'page': page, 'page_size': page_size,
            'currency': currency, 'items': [public_row(row, currency) for row in selected]}


def public_row(row: dict[str, Any], currency: dict[str, Any]) -> dict[str, Any]:
    cost = decimal_cost(row['cost_usd'])
    keys = ('id','period','provider','model_id','agent_id','agent_name','operation','origin','profile','input_tokens','output_tokens','cached_tokens','reasoning_tokens','duration_ms','status','cost_source')
    return {**{key: row[key] for key in keys}, 'created_at': datetime.fromtimestamp(row['created'], ZoneInfo('UTC')).isoformat() if row['created'] is not None else None,
            'cost_usd': float(cost) if cost is not None else None,
            'cost_ccy': float(cost * Decimal(str(currency['usd_rate']))) if cost is not None else None}


def export_csv(query: UsageQuery, scope: Any) -> str:
    currency = currency_context()
    rows, _ = records(query, scope)
    output = io.StringIO(newline='')
    fields = ['record_type','created_at','period','provider','model_id','agent_id','agent_name','operation','origin','profile','input_tokens','output_tokens','cached_tokens','reasoning_tokens','cost_usd','cost_ccy','currency','cost_source','status','duration_ms']
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction='ignore')
    writer.writeheader()
    for row in rows:
        values = {**public_row(row, currency), 'currency': currency['code'], 'record_type': 'monthly_legacy' if row['status'] == 'legacy' else 'call'}
        # Category labels are user-controlled; export them as spreadsheet text.
        for key, value in values.items():
            if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
                values[key] = "'" + value
        writer.writerow(values)
    return '\ufeff' + output.getvalue()


def department_monthly_rollup(scope: Any, *, ai_cfg: dict[str, Any] | None = None, timezone: str = 'UTC') -> dict[str, dict[str, Any]]:
    """Aggregate current-month actual and API-equivalent spend per office department."""
    zone = ZoneInfo(timezone)
    today = datetime.now(zone).date()
    start = today.replace(day=1)
    end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    rows, _ = records(UsageQuery(start, end, timezone), scope)
    rollup: dict[str, dict[str, Any]] = {}
    for row in rows:
        dept = str(row.get('department_id') or 'direction')
        bucket = rollup.setdefault(dept, {
            'calls': 0,
            'input_tokens': 0,
            'output_tokens': 0,
            'cost_usd': Decimal(0),
            'api_equivalent_cost_usd': Decimal(0),
        })
        if row.get('status') != 'legacy':
            bucket['calls'] += 1
        bucket['input_tokens'] += int(row.get('input_tokens') or 0)
        bucket['output_tokens'] += int(row.get('output_tokens') or 0)
        bucket['cost_usd'] += decimal_cost(row.get('cost_usd')) or Decimal(0)
        bucket['api_equivalent_cost_usd'] += decimal_cost(row.get('api_equivalent_cost_usd')) or Decimal(0)
    return {
        dept: {
            'calls': data['calls'],
            'input_tokens': data['input_tokens'],
            'output_tokens': data['output_tokens'],
            'cost_usd': float(data['cost_usd']),
            'api_equivalent_cost_usd': float(data['api_equivalent_cost_usd']),
        }
        for dept, data in rollup.items()
    }


def office_usage_report(scope: Any, *, days: int = 30, timezone: str = 'UTC') -> dict[str, Any]:
    """Workspace-scoped AI spend by department, user, and subscription ROI."""
    from backend.config.app_config import load_params
    from backend.services.agent_office_org import load_office_org

    zone = ZoneInfo(timezone)
    today = datetime.now(zone).date()
    start = today - timedelta(days=max(1, min(365, days)) - 1)
    query = UsageQuery(start=start, end=today, timezone=timezone, group_by='department')
    rows, _ = records(query, scope)
    currency = currency_context()
    cfg = load_params(strict_env=False)
    ai_cfg = cfg.ai if isinstance(cfg.ai, dict) else {}
    org = load_office_org(ai_cfg)
    dept_meta = {d.id: d for d in org.departments}

    total_equiv = Decimal(0)
    total_actual = Decimal(0)
    total_tokens = 0
    by_dept: dict[str, dict[str, Any]] = {}
    by_user: dict[str, dict[str, Any]] = {}
    by_billing: dict[str, dict[str, Any]] = {}
    by_provider_sub: dict[str, dict[str, Any]] = {}

    for row in rows:
        dept = str(row.get('department_id') or 'direction')
        user = str(row.get('user_id') or 'unattributed')
        mode = str(row.get('billing_mode') or 'api')
        provider = str(row.get('provider') or 'unknown')
        actual = decimal_cost(row.get('cost_usd')) or Decimal(0)
        equiv = decimal_cost(row.get('api_equivalent_cost_usd')) or actual
        tokens = int(row.get('input_tokens') or 0) + int(row.get('output_tokens') or 0)
        total_actual += actual
        total_equiv += equiv
        total_tokens += tokens

        for bucket_map, key in ((by_dept, dept), (by_user, user), (by_billing, mode)):
            b = bucket_map.setdefault(key, {
                'key': key, 'calls': 0, 'tokens': 0,
                'cost_usd': Decimal(0), 'api_equivalent_cost_usd': Decimal(0),
            })
            if row.get('status') != 'legacy':
                b['calls'] += 1
            b['tokens'] += tokens
            b['cost_usd'] += actual
            b['api_equivalent_cost_usd'] += equiv

        if mode == 'subscription':
            sub_b = by_provider_sub.setdefault(provider, {
                'provider': provider, 'calls': 0, 'tokens': 0, 'api_equivalent_cost_usd': Decimal(0),
            })
            sub_b['calls'] += 1
            sub_b['tokens'] += tokens
            sub_b['api_equivalent_cost_usd'] += equiv

    departments_out = []
    for dept_id, dept in dept_meta.items():
        data = by_dept.get(dept_id, {'calls': 0, 'tokens': 0, 'cost_usd': Decimal(0), 'api_equivalent_cost_usd': Decimal(0)})
        share = float((data['api_equivalent_cost_usd'] / total_equiv) * 100) if total_equiv > 0 else 0.0
        departments_out.append({
            'department_id': dept_id,
            'name': dept.name,
            'calls': data['calls'],
            'tokens': data['tokens'],
            'cost_usd': float(data['cost_usd']),
            'api_equivalent_cost_usd': float(data['api_equivalent_cost_usd']),
            'share_pct': round(share, 1),
            'budget_monthly_eur': dept.budget_monthly_eur,
        })
    departments_out.sort(key=lambda item: (-item['api_equivalent_cost_usd'], -item['calls'], item['department_id']))

    configured_subs = ai_cfg.get('subscriptions') if isinstance(ai_cfg.get('subscriptions'), dict) else {}
    subscription_roi = []
    for provider in sorted(set(configured_subs.keys()) | set(by_provider_sub.keys())):
        sub_cfg = configured_subs.get(provider) if isinstance(configured_subs.get(provider), dict) else {}
        monthly_fee = float(sub_cfg.get('monthly_fee_usd') or 0.0)
        usage = by_provider_sub.get(provider, {'calls': 0, 'tokens': 0, 'api_equivalent_cost_usd': Decimal(0)})
        equiv_usd = float(usage['api_equivalent_cost_usd'])
        subscription_roi.append({
            'provider': provider,
            'monthly_fee_usd': monthly_fee,
            'api_equivalent_cost_usd': round(equiv_usd, 4),
            'net_savings_usd': round(equiv_usd - monthly_fee, 4),
            'calls': usage['calls'],
            'tokens': usage['tokens'],
        })

    users_out = [
        {
            'user_id': k,
            'calls': v['calls'],
            'tokens': v['tokens'],
            'cost_usd': float(v['cost_usd']),
            'api_equivalent_cost_usd': float(v['api_equivalent_cost_usd']),
        }
        for k, v in sorted(by_user.items(), key=lambda pair: (-pair[1]['api_equivalent_cost_usd'], pair[0]))
    ]

    return {
        'currency': currency,
        'days': days,
        'start': start.isoformat(),
        'end': today.isoformat(),
        'total_cost_usd': float(total_actual),
        'total_api_equivalent_cost_usd': float(total_equiv),
        'total_tokens': total_tokens,
        'departments': departments_out,
        'users': users_out,
        'billing_modes': [
            {
                'mode': k,
                'calls': v['calls'],
                'tokens': v['tokens'],
                'cost_usd': float(v['cost_usd']),
                'api_equivalent_cost_usd': float(v['api_equivalent_cost_usd']),
            }
            for k, v in sorted(by_billing.items())
        ],
        'subscription_roi': subscription_roi,
    }
