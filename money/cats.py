"""Turn Plaid's categories into ours. Your own rules (name text -> category) win."""

PFC = {
    'FOOD_AND_DRINK_GROCERIES': 'Groceries',
    'FOOD_AND_DRINK': 'Dining',
    'TRANSPORTATION': 'Gas & auto',
    'TRAVEL': 'Travel',
    'GENERAL_MERCHANDISE': 'Shopping',
    'HOME_IMPROVEMENT': 'Home & garden',
    'PERSONAL_CARE': 'Personal care',
    'MEDICAL': 'Health',
    'ENTERTAINMENT': 'Entertainment',
    'GENERAL_SERVICES_INSURANCE': 'Insurance',
    'GENERAL_SERVICES_AUTOMOTIVE': 'Gas & auto',
    'GENERAL_SERVICES_EDUCATION': 'Education',
    'GENERAL_SERVICES_CHILDCARE': 'Kids',
    'GENERAL_SERVICES': 'Services',
    'GOVERNMENT_AND_NON_PROFIT_DONATIONS': 'Gifts & giving',
    'GOVERNMENT_AND_NON_PROFIT': 'Taxes & fees',
    'BANK_FEES': 'Taxes & fees',
    'RENT_AND_UTILITIES_RENT': 'Housing',
    'RENT_AND_UTILITIES': 'Utilities',
    'LOAN_PAYMENTS_CREDIT_CARD_PAYMENT': 'Card payments',
    'LOAN_PAYMENTS_MORTGAGE_PAYMENT': 'Housing',
    'LOAN_PAYMENTS': 'Loans',
    'TRANSFER_OUT_INVESTMENT_AND_RETIREMENT_FUNDS': 'Saving & investing',
    'TRANSFER_OUT_SAVINGS': 'Saving & investing',
    'TRANSFER_OUT_TRANSFER_OUT_FROM_APPS': 'Cash & Zelle',
    'TRANSFER_OUT_WITHDRAWAL': 'Cash & Zelle',
    'TRANSFER_IN': 'Transfers',
    'TRANSFER_OUT': 'Transfers',
    'INCOME': 'Income',
}

# Money moving between your own accounts, pay and saving: not spending
NOT_SPENDING = {'Card payments', 'Transfers', 'Income', 'Saving & investing'}
SPENDING = ['Groceries', 'Dining', 'Shopping', 'Amazon', 'Gas & auto', 'Travel', 'Home & garden', 'Housing',
            'Utilities', 'Subscriptions', 'Insurance', 'Health', 'Personal care', 'Entertainment', 'Education', 'Kids',
            'Gifts & giving', 'Cash & Zelle', 'Services', 'Loans', 'Taxes & fees', 'Other']
OTHER = ['Card payments', 'Transfers', 'Saving & investing', 'Income']


def is_pay(cat):
    return cat == 'Income' or cat.startswith('Pay:')


def is_unlinked_card(cat):
    """Payments to a card you haven't linked: "Card: <name>". Counted as spending until the card is linked."""
    return cat.startswith('Card:')


def is_lumpy(cat):
    """Bills and card payments: real spending, but they don't show day-to-day habits."""
    return cat in ('Housing', 'Utilities') or is_unlinked_card(cat)


DEFAULT_RULES = {  # well-known national brands only; your own rules (Settings → Rules) add to these
    'AUDIBLE': 'Subscriptions', 'APPLE.COM/BILL': 'Subscriptions', 'APPLE DIGITAL': 'Subscriptions',
    'NETFLIX': 'Subscriptions', 'SPOTIFY': 'Subscriptions', 'HULU': 'Subscriptions', 'DISNEY PLUS': 'Subscriptions',
    'YOUTUBE': 'Subscriptions', 'PLANET FITNESS': 'Subscriptions', 'PLAYSTATION': 'Subscriptions', 'XBOX': 'Subscriptions',
    'FIDELITY': 'Saving & investing', 'FID BKG SVC': 'Saving & investing', 'VANGUARD': 'Saving & investing',
    'AMAZON': 'Amazon', 'AMZN': 'Amazon', 'ZELLE PAYMENT TO': 'Cash & Zelle', 'VENMO': 'Cash & Zelle',
    'ATM WITHDRAWAL': 'Cash & Zelle', 'TEMPORARY HOLD': 'Transfers',
}


def categorize(t, rules):
    text = f"{t.get('name') or ''} {t.get('merchant') or ''}".upper()
    for match, cat in sorted(rules.items(), key=lambda kv: -len(kv[0])):
        # "A & B" means the name must contain both A and B. Pay rules only apply to money coming in.
        if all(p.strip() in text for p in match.upper().split(' & ')) and \
                not (is_pay(cat) and (t.get('amount') or 0) > 0):
            return cat
    detail, primary = t.get('pfc_detail') or '', t.get('pfc') or ''
    if detail in PFC:
        return PFC[detail]
    best = max((k for k in PFC if detail.startswith(k)), key=len, default=None)
    return PFC[best] if best else PFC.get(primary, 'Other')
