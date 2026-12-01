"""The terms menu (check/RULES.md B4) and its strict checks. No defaults: a term the agreement does not state means
stop and ask. Each convention has one allowed value; an agreement stating another is off the menu."""
import re

ONE_VALUE = {
    'fee_start': 'first_close', 'base_in_period': 'commitment', 'base_after_period': 'share_of_held_cost',
    'held_cost_share': 'commitment_over_all_commitments_gp_included', 'held_cost_measured': 'end_of_previous_quarter',
    'held_cost_moves': 'sales_writeoffs_purchases_only', 'full_quarter': 'one_quarter_of_yearly',
    'part_quarter': 'days_over_days_in_quarter_both_ends_counted', 'billing': 'quarterly_in_advance_first_day',
    'rounding': 'exact_then_half_up_to_cent_once_per_partner_quarter',
    'later_close': {'pays_back_to': 'first_close', 'through': 'admission_quarter', 'interest': 'none'},
}
FIELDS = ['first_close_date', 'fee_start', 'investment_period', 'rate_in_period', 'base_in_period',
          'rate_after_period', 'base_after_period', 'held_cost_share', 'held_cost_measured', 'held_cost_moves',
          'full_quarter', 'part_quarter', 'billing', 'rounding', 'fee_free', 'side_letters', 'later_close']
FEE_SETTING = ['investment_period', 'rate_in_period', 'rate_after_period', 'side_letters']
PLAIN = {
    'first_close_date': 'first closing date', 'fee_start': 'date the fee starts',
    'investment_period': 'length of the investment period', 'rate_in_period': 'yearly rate during the investment period',
    'base_in_period': 'fee base during the investment period', 'rate_after_period': 'yearly rate after the investment period',
    'base_after_period': 'fee base after the investment period', 'held_cost_share': "each partner's share of held cost",
    'held_cost_measured': 'date held cost is measured', 'held_cost_moves': 'what changes held cost',
    'full_quarter': 'fee for a full quarter', 'part_quarter': 'fee for a part quarter',
    'billing': 'when the fee is charged', 'rounding': 'rounding', 'fee_free': 'partners who pay no fee',
    'side_letters': 'side-letter rate cut', 'later_close': 'catch-up for later investors',
}
RATE = re.compile(r'\d{1,2}\.\d{2}')
DATE = re.compile(r'\d{4}-\d{2}-\d{2}')
PID = re.compile(r'P\d{2,3}')


class Problem(Exception):
    def __init__(self, reason, field, sentence):
        super().__init__(sentence)
        self.reason, self.field, self.sentence = reason, field, sentence


def check_menu(terms):
    """Every field present, each value on the menu. Raises Problem(missing_field | off_menu, field, sentence)."""
    for f in FIELDS:
        if f not in terms:
            raise Problem('missing_field', f, f'The {PLAIN[f]} is missing from the terms.')
    for f, want in ONE_VALUE.items():
        if terms[f]['value'] != want:
            raise Problem('off_menu', f, f'The {PLAIN[f]} must be {want!r}; an agreement saying otherwise is not one this calculator handles.')
    v = terms['first_close_date']['value']
    if not isinstance(v, str) or not DATE.fullmatch(v):
        raise Problem('off_menu', 'first_close_date', 'The first closing date must be a date written YYYY-MM-DD.')
    v = terms['investment_period']['value']
    if not (isinstance(v, dict) and set(v) == {'years_after_first_close'} and isinstance(v['years_after_first_close'], int)
            and 1 <= v['years_after_first_close'] <= 10):
        raise Problem('off_menu', 'investment_period', 'The investment period must be {"years_after_first_close": n}, n from 1 to 10.')
    for f in ('rate_in_period', 'rate_after_period'):
        v = terms[f]['value']
        if not isinstance(v, str) or not RATE.fullmatch(v):
            raise Problem('off_menu', f, f'The {PLAIN[f]} must be a percent written with two decimals, such as "2.25".')
    if float(terms['rate_after_period']['value']) >= float(terms['rate_in_period']['value']):
        raise Problem('off_menu', 'rate_after_period', 'The rate after the investment period must be lower than the rate during it.')
    v = terms['fee_free']['value']
    if not (isinstance(v, list) and v and all(isinstance(x, str) and PID.fullmatch(x) for x in v)):
        raise Problem('off_menu', 'fee_free', 'The partners who pay no fee must be a list of partner ids.')
    v = terms['side_letters']['value']
    if not isinstance(v, list):
        raise Problem('off_menu', 'side_letters', 'The side-letter cuts must be a list.')
    for s in v:
        if not (isinstance(s, dict) and set(s) == {'partner_id', 'cut_points', 'applies'} and isinstance(s['partner_id'], str)
                and PID.fullmatch(s['partner_id']) and isinstance(s['cut_points'], str) and RATE.fullmatch(s['cut_points'])
                and s['applies'] == 'both_periods_and_catch_up'):
            raise Problem('off_menu', 'side_letters', 'Each side-letter cut must be {partner_id, cut_points, applies: "both_periods_and_catch_up"}.')
        if float(s['cut_points']) >= float(terms['rate_after_period']['value']) or float(s['cut_points']) <= 0:
            raise Problem('off_menu', 'side_letters', 'A side-letter cut must leave every rate above zero.')


def check_books(terms, partners, first_close):
    """The terms against the books: the first close, the GP partner, the side-letter holders."""
    if terms['first_close_date']['value'] != first_close:
        raise Problem('first_close_differs', 'first_close_date', 'The first closing date in the terms is not the one in the books.')
    gp = sorted(p['partner_id'] for p in partners if p['kind'] == 'gp')
    if sorted(terms['fee_free']['value']) != gp:
        raise Problem('unknown_partner', 'fee_free', 'The partners who pay no fee do not match the GP partner in the books.')
    holders = sorted(p['partner_id'] for p in partners if p['side_letter_id'])
    if sorted(s['partner_id'] for s in terms['side_letters']['value']) != holders:
        raise Problem('unknown_partner', 'side_letters', 'The side-letter cuts do not name the side-letter holders in the books.')


def schema():
    """The JSON schema of the terms argument. Values are left open here so that a wrong value gets the calculator's
    own typed refusal (off_menu, missing_field), which counts toward the limit of two; the allowed values are listed
    in the tool's description."""
    src = {'type': 'object', 'properties': {'doc_id': {'type': 'string'}, 'clause': {'type': 'string'}},
           'required': ['doc_id', 'clause'], 'additionalProperties': False}
    field = {'type': 'object', 'properties': {'value': {}, 'source': src, 'quote': {'type': 'string'}},
             'required': ['value', 'source', 'quote'], 'additionalProperties': False}
    return {'type': 'object', 'properties': {f: field for f in FIELDS}, 'additionalProperties': False}


def menu_text():
    """The menu as plain lines for the tool description."""
    lines = []
    for f in FIELDS:
        if f in ONE_VALUE:
            lines.append(f'{f}: {ONE_VALUE[f]!r} ({PLAIN[f]})')
    lines += ['first_close_date: a date YYYY-MM-DD, equal to the books\' first close',
              'investment_period: {"years_after_first_close": n}; the period ends the day before the nth anniversary',
              'rate_in_period, rate_after_period: percent a year as text with two decimals, e.g. "2.25"',
              'fee_free: list of partner ids (the GP partner)',
              'side_letters: list of {"partner_id", "cut_points" (e.g. "0.15"), "applies": "both_periods_and_catch_up"}']
    return '; '.join(lines)
