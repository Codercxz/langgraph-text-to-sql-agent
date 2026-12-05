"""Build a fictional sample database for the local demo."""

from contextlib import closing
import sqlite3


def build_sample(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            CREATE TABLE customers (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL
            );
            CREATE TABLE products (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                category TEXT NOT NULL, price_cents INTEGER NOT NULL
            );
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
                ordered_on TEXT NOT NULL, status TEXT NOT NULL
            );
            CREATE TABLE order_items (
                order_id INTEGER NOT NULL REFERENCES orders(id),
                product_id INTEGER NOT NULL REFERENCES products(id),
                quantity INTEGER NOT NULL,
                PRIMARY KEY (order_id, product_id)
            );
        """)
        db.executemany("INSERT INTO customers VALUES (?, ?, ?)", [
            (1, "Mina Torres", "Portland"), (2, "Sam Okafor", "Seattle"),
            (3, "Noor Patel", "Portland"), (4, "Riley Chen", "Vancouver"),
            (5, "Alex Vega", "Seattle"),
        ])
        db.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", [
            (1, "Grid Notebook", "Paper", 800), (2, "Field Sketchbook", "Paper", 1600),
            (3, "Brush Pen", "Tools", 500), (4, "Cutting Mat", "Tools", 2400),
            (5, "Canvas Pouch", "Storage", 1800),
        ])
        db.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)", [
            (1, 1, "2025-02-03", "completed"), (2, 2, "2025-02-08", "completed"),
            (3, 3, "2025-02-21", "cancelled"), (4, 4, "2025-03-06", "completed"),
            (5, 1, "2025-03-17", "completed"), (6, 2, "2025-04-02", "pending"),
            (7, 5, "2025-04-14", "completed"),
        ])
        db.executemany("INSERT INTO order_items VALUES (?, ?, ?)", [
            (1, 1, 2), (1, 3, 3), (2, 2, 1), (2, 4, 1), (3, 1, 4),
            (4, 2, 2), (4, 5, 1), (5, 3, 4), (5, 5, 2), (6, 4, 2),
            (7, 1, 3), (7, 3, 2),
        ])
