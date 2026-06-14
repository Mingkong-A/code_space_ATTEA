"""Data-access layer for ASBO.

Repository modules are the intended home for SQL keyed to specific tables
(members, stock_batches, recipes, baking_sessions, monthly_budgets, app_users).

During this structural refactor, most queries remain inline in their page or
feature module: extracting business-critical SQL (FEFO, stock, purchase, budget)
carries behavior risk and is deferred to a separate, individually-tested step.
The modules here document where each table's queries live today and provide the
landing spot for that migration.
"""
