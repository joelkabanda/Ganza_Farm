PRAGMA foreign_keys=ON;
CREATE TABLE users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    username TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_hash TEXT NOT NULL,

    role TEXT NOT NULL
        CHECK (role IN ('admin', 'attendant')),

    is_active INTEGER NOT NULL DEFAULT 1
        CHECK (is_active IN (0, 1)),

    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE cows (
    cow_id INTEGER PRIMARY KEY AUTOINCREMENT,

    tag_number TEXT NOT NULL COLLATE NOCASE UNIQUE,
    cow_name TEXT NOT NULL,
    breed TEXT,
    date_of_birth TEXT,

    registration_date TEXT NOT NULL
        DEFAULT (date('now', 'localtime')),

    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN (
            'active', 'sold', 'deceased'
        )),

    registered_by INTEGER NOT NULL,

    FOREIGN KEY (registered_by)
        REFERENCES users(user_id)
);
CREATE TABLE milk_prices (
    price_id INTEGER PRIMARY KEY AUTOINCREMENT,

    price_per_cup INTEGER NOT NULL
        CHECK (
            typeof(price_per_cup) = 'integer'
            AND price_per_cup > 0
        ),

    effective_from TEXT NOT NULL UNIQUE,
    set_by INTEGER NOT NULL,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (set_by)
        REFERENCES users(user_id)
);
CREATE TABLE milk_sales (
    sale_id INTEGER PRIMARY KEY AUTOINCREMENT,

    sale_date TEXT NOT NULL
        DEFAULT (date('now', 'localtime')),

    price_id INTEGER NOT NULL,

    cups_sold INTEGER NOT NULL
        CHECK (
            typeof(cups_sold) = 'integer'
            AND cups_sold > 0
        ),

    unit_price INTEGER NOT NULL
        CHECK (
            typeof(unit_price) = 'integer'
            AND unit_price > 0
        ),

    total_amount INTEGER
        GENERATED ALWAYS AS
        (cups_sold * unit_price) STORED,

    recorded_by INTEGER NOT NULL,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (price_id)
        REFERENCES milk_prices(price_id),

    FOREIGN KEY (recorded_by)
        REFERENCES users(user_id)
);
CREATE TABLE expense_categories (
    category_id INTEGER PRIMARY KEY AUTOINCREMENT,

    category_name TEXT NOT NULL
        COLLATE NOCASE UNIQUE,

    description TEXT
);
CREATE TABLE expenses (
    expense_id INTEGER PRIMARY KEY AUTOINCREMENT,

    expense_date TEXT NOT NULL
        DEFAULT (date('now', 'localtime')),

    category_id INTEGER NOT NULL,
    cow_id INTEGER,
    description TEXT NOT NULL,

    amount INTEGER NOT NULL
        CHECK (
            typeof(amount) = 'integer'
            AND amount >= 0
        ),

    recorded_by INTEGER NOT NULL,

    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (category_id)
        REFERENCES expense_categories(category_id),

    FOREIGN KEY (cow_id)
        REFERENCES cows(cow_id),

    FOREIGN KEY (recorded_by)
        REFERENCES users(user_id)
);
CREATE TABLE cow_treatments (
    treatment_id INTEGER PRIMARY KEY AUTOINCREMENT,

    expense_id INTEGER NOT NULL UNIQUE,

    diagnosis TEXT NOT NULL,
    treatment_given TEXT NOT NULL,
    veterinarian TEXT,
    next_visit_date TEXT,
    notes TEXT,

    FOREIGN KEY (expense_id)
        REFERENCES expenses(expense_id)
);
CREATE INDEX idx_sales_date
ON milk_sales(sale_date);
CREATE INDEX idx_expenses_date
ON expenses(expense_date);
CREATE INDEX idx_expenses_cow
ON expenses(cow_id);
CREATE INDEX idx_expenses_category
ON expenses(category_id);
CREATE VIEW v_milk_sales AS

SELECT
    s.sale_id,
    s.sale_date,
    s.cups_sold,
    s.unit_price,
    s.total_amount,
    u.full_name AS recorded_by

FROM milk_sales s

JOIN users u
ON s.recorded_by = u.user_id;
CREATE VIEW v_farm_expenses AS

SELECT
    e.expense_id,
    e.expense_date,
    ec.category_name,
    c.tag_number,
    c.cow_name,
    e.description,
    e.amount,
    u.full_name AS recorded_by

FROM expenses e

JOIN expense_categories ec
ON e.category_id = ec.category_id

LEFT JOIN cows c
ON e.cow_id = c.cow_id

JOIN users u
ON e.recorded_by = u.user_id;
CREATE VIEW v_cow_treatments AS

SELECT
    t.treatment_id,
    c.cow_id,
    c.tag_number,
    c.cow_name,
    e.expense_date AS treatment_date,
    t.diagnosis,
    t.treatment_given,
    t.veterinarian,
    e.amount AS treatment_cost,
    t.next_visit_date,
    t.notes

FROM cow_treatments t

JOIN expenses e
ON t.expense_id = e.expense_id

JOIN cows c
ON e.cow_id = c.cow_id;
CREATE VIEW v_daily_finances AS

SELECT
    transaction_date,

    SUM(cups) AS total_cups,

    SUM(income) AS total_income,

    SUM(expense) AS total_expenses,

    SUM(income) - SUM(expense) AS net_income

FROM (

    SELECT
        sale_date AS transaction_date,
        cups_sold AS cups,
        total_amount AS income,
        0 AS expense
    FROM milk_sales

    UNION ALL

    SELECT
        expense_date AS transaction_date,
        0 AS cups,
        0 AS income,
        amount AS expense
    FROM expenses

)

GROUP BY transaction_date;
CREATE TRIGGER validate_sale_price
BEFORE INSERT ON milk_sales
FOR EACH ROW
BEGIN

    SELECT CASE
        WHEN NOT EXISTS (
            SELECT 1
            FROM milk_prices
            WHERE price_id = NEW.price_id
              AND price_per_cup = NEW.unit_price
              AND effective_from = (
                  SELECT MAX(effective_from)
                  FROM milk_prices
                  WHERE effective_from <= NEW.sale_date
              )
        )
        THEN RAISE(
            ABORT,
            'Invalid milk price for sale date'
        )
    END;

END;
CREATE TRIGGER protect_milk_price
BEFORE UPDATE ON milk_prices
FOR EACH ROW
BEGIN

    SELECT RAISE(
        ABORT,
        'Insert a new milk price instead'
    );

END;
CREATE TRIGGER validate_cow_treatment
BEFORE INSERT ON cow_treatments
FOR EACH ROW
BEGIN

    SELECT CASE
        WHEN NOT EXISTS (
            SELECT 1
            FROM expenses e
            JOIN expense_categories c
              ON e.category_id = c.category_id
            WHERE e.expense_id = NEW.expense_id
              AND e.cow_id IS NOT NULL
              AND c.category_name = 'Treatment'
        )
        THEN RAISE(
            ABORT,
            'Treatment requires a cow treatment expense'
        )
    END;

END;
INSERT INTO expense_categories(category_name) VALUES ('Animal Feeds'),('Treatment'),('Transport'),('Labour'),('Electricity'),('Water'),('Equipment'),('Maintenance'),('Other');
