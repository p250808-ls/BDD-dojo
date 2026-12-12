"""示範商店（漏洞版）——只用來教學，絕對不要用在正式環境。

這個版本「看起來功能都正常」，正常購物流程完全沒問題，
但七種商業邏輯防護全部漏掉。用它跑同一套規格，
就能看到守門員（測試）把漏洞一個個抓出來。

執行方式（在 practice/ 底下；CI 不設 SHOP_IMPL，只跑安全版）：
    SHOP_IMPL=vulnerable uv run --group dev pytest ecommerce_security                （macOS / Linux）
    $env:SHOP_IMPL="vulnerable"; uv run --group dev pytest ecommerce_security        （Windows PowerShell）
"""
from __future__ import annotations

from ecommerce_security.shop import Order, Shop, ShopError


class VulnerableShop(Shop):
    _next_id = 1001

    def place_order(self, user, items, client_price=None, client_total=None, coupons=()):
        if user not in self.members:
            raise ShopError("請先登入")

        lines = []
        for pid, raw_qty in items:
            qty = float(raw_qty)                      # 漏洞 3：沒檢查整數、正數、上限
            product = self.products[pid]
            price = client_price if client_price is not None else product.price  # 漏洞 1：採信前端價格
            if product.stock < qty:
                raise ShopError("庫存不足")
            self._simulate_db_latency()               # 檢查完、還沒寫回之間的空檔（並行測試會調大）
            product.stock -= qty                      # 漏洞 5：檢查和扣庫存分開做，沒有鎖
            lines.append((pid, qty, price))

        subtotal = sum(qty * price for _, qty, price in lines)
        discount = 0
        for code in coupons:                          # 漏洞 4：可疊加、可重複使用
            discount += self.coupons[code].amount
        total = client_total if client_total is not None else subtotal - discount  # 漏洞 1、4

        oid = str(VulnerableShop._next_id)            # 漏洞 2：流水號，可以猜
        VulnerableShop._next_id += 1
        order = Order(oid, user, lines, subtotal, discount, total, self.members[user])
        self.orders[oid] = order
        return order

    def get_order(self, user, oid):
        order = self.orders.get(oid)                  # 漏洞 2：沒檢查擁有者
        if order is None:
            raise ShopError("訂單不存在")
        return order

    def handle_payment_notification(self, params):
        order = self.orders[params["order_id"]]       # 漏洞 6：沒驗簽章、沒對金額、沒防重送
        order.status = "已付款"
        order.payment_records.append(params.get("txn_id"))
        return order

    def payment_return_page(self, user, oid):
        order = self.get_order(user, oid)
        order.status = "已付款"                       # 漏洞 6：導回頁面就當作付款成功
        return f"訂單狀態：{order.status}"

    def admin_set_status(self, oid, target):
        order = self.orders[oid]                      # 漏洞 7：任何狀態都能直接改
        order.status = target
        return order
