"""檢查客戶隔離用的假資料（由 AI 維護）：每張「每個客戶分開」的表，兩個客戶都至少要有一筆。"""


def prepare(db, tenants):
    for tenant in tenants:
        db.execute("INSERT INTO customers (id, name, plan) VALUES (%s, '假公司', '基本')", [tenant])
        ticket = db.execute("INSERT INTO tickets (customer_id, title) VALUES (%s, '假工單') RETURNING id", [tenant])
        db.execute("INSERT INTO comments (ticket_id, words) VALUES (%s, '假留言')", ticket.fetchone())
