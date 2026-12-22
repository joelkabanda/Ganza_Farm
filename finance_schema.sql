-- Version 1: additive upgrade; existing sales, expenses and accounts remain intact.
CREATE TABLE IF NOT EXISTS boss_withdrawals (
    withdrawal_id INTEGER PRIMARY KEY AUTOINCREMENT,
    withdrawal_date TEXT NOT NULL DEFAULT (date('now', 'localtime')),
    amount INTEGER NOT NULL CHECK (typeof(amount) = 'integer' AND amount > 0),
    signed_by INTEGER NOT NULL REFERENCES users(user_id),
    signer_name TEXT NOT NULL,
    note TEXT,
    signed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS accounting_resets (
    reset_id INTEGER PRIMARY KEY AUTOINCREMENT,
    reset_date TEXT NOT NULL DEFAULT (date('now', 'localtime')),
    sale_cutoff INTEGER NOT NULL,
    expense_cutoff INTEGER NOT NULL,
    withdrawal_cutoff INTEGER NOT NULL,
    closing_income INTEGER NOT NULL,
    closing_expenses INTEGER NOT NULL,
    closing_cups INTEGER NOT NULL,
    closing_withdrawals INTEGER NOT NULL,
    closing_balance INTEGER NOT NULL,
    reset_by INTEGER NOT NULL REFERENCES users(user_id),
    signer_name TEXT NOT NULL,
    note TEXT NOT NULL,
    reset_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS entry_deletions (
    deletion_id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_type TEXT NOT NULL,
    entry_id INTEGER NOT NULL,
    deleted_by INTEGER NOT NULL,
    actor_name TEXT NOT NULL,
    original_amount INTEGER,
    details TEXT NOT NULL DEFAULT '',
    deletion_date TEXT NOT NULL DEFAULT (date('now', 'localtime')),
    deleted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE VIEW IF NOT EXISTS v_financial_report AS
SELECT transaction_date,
       SUM(cups) AS total_cups,
       SUM(income) AS total_income,
       SUM(expense) AS total_expenses,
       SUM(income) - SUM(expense) AS operating_profit,
       SUM(withdrawal) AS total_withdrawals,
       SUM(income) - SUM(expense) - SUM(withdrawal) AS net_income
FROM (
    SELECT sale_date AS transaction_date, cups_sold AS cups,
           total_amount AS income, 0 AS expense, 0 AS withdrawal
    FROM milk_sales
    UNION ALL
    SELECT expense_date, 0, 0, amount, 0 FROM expenses
    UNION ALL
    SELECT withdrawal_date, 0, 0, 0, amount FROM boss_withdrawals
)
GROUP BY transaction_date;
