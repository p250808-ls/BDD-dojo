"""示範商店（安全版）。

這是教學用的簡化商店，用記憶體存資料，重點是示範七種商業邏輯防護：
1. 價格竄改      → 價格一律從資料庫查，不採信前端傳來的價格／總金額
2. 越權查看訂單  → 查詢時檢查擁有者；訂單編號用 UUID
3. 數量金額異常  → 數量只接受 1–99 的整數
4. 優惠券濫用    → 每位會員限用一次、每筆訂單限用一張、折抵後不低於 0
5. 超賣          → 檢查庫存與扣庫存在同一個鎖（交易）裡完成
6. 付款狀態偽造  → 只接受簽章正確、金額相符的金流通知；重送只處理一次
7. 流程跳步      → 訂單狀態只能依規定順序前進
"""
from __future__ import annotations

import hashlib
import hmac
import threading
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field


class ShopError(Exception):
    """商店拒絕操作時丟出的錯誤，訊息會直接給使用者看。"""


QTY_MIN, QTY_MAX = 1, 99
QTY_MSG = f"數量必須是 {QTY_MIN} 到 {QTY_MAX} 的整數"

# 管理員可以手動做的狀態轉換（「已付款」只能由金流通知產生）
ALLOWED_TRANSITIONS = {
    "待付款": {"已取消"},
    "已付款": {"已出貨", "已取消"},
    "已出貨": {"已完成"},
    "已取消": set(),
    "已完成": set(),
}


# 商品編號、優惠券代碼是 dict 的鍵；品名程式不會讀，只寫在規格表格給人看，所以不另外存
@dataclass
class Product:
    price: int
    stock: int


@dataclass
class Coupon:
    amount: int
    used_by: set = field(default_factory=set)


@dataclass
class Order:
    oid: str
    owner: str
    lines: list          # [(商品編號, 數量, 單價)]
    subtotal: int
    discount: int
    total: int
    address: str
    status: str = "待付款"
    payment_records: list = field(default_factory=list)


def sign(params: dict, secret: bytes) -> str:
    """模擬金流商的簽章：把參數依名稱排序後做 HMAC-SHA256。

    注意：這只是教學用的簡化版。實際串接綠界、藍新時，請使用官方 SDK
    或官方文件的 CheckMacValue／TradeSha 演算法，不要自己發明。
    """
    # 分隔符號換成別的字元，算出來的簽章兩邊（送出端、驗證端）一樣跟著變，規格從外面看不出差別
    message = "&".join(f"{k}={params[k]}" for k in sorted(params))  # pragma: no mutate
    return hmac.new(secret, message.encode(), hashlib.sha256).hexdigest()


class Shop:
    def __init__(self, payment_secret: bytes):
        self.products: dict[str, Product] = {}
        self.members: dict[str, str] = {}          # 會員名稱 → 收件地址
        self.coupons: dict[str, Coupon] = {}
        self.orders: dict[str, Order] = {}
        self.payment_secret = payment_secret
        self._processed_payments: set[str] = set()
        self._lock = threading.Lock()              # 模擬資料庫交易
        self.db_delay = 0                          # 模擬資料庫延遲（秒）；並行測試會調大

    def _simulate_db_latency(self):
        """模擬「讀到資料」和「寫回資料」之間的資料庫延遲。

        平常是 0。並行測試會把 db_delay 調大，讓檢查和寫入之間多一段空檔，
        比較容易被別的執行緒插隊。只有掛勾剛好夾在檢查和寫入中間時才抓得到漏洞，
        不是保證：掛勾留在鎖裡、或程式根本沒呼叫它，競態照樣測不出來。
        """
        time.sleep(self.db_delay)

    # ---------- 建立測試資料 ----------
    def add_product(self, pid, price, stock):
        self.products[pid] = Product(int(price), int(stock))

    def add_member(self, name, address=""):
        self.members[name] = address or f"{name}的收件地址：台北市測試路 1 號"

    def add_coupon(self, code, amount):
        self.coupons[code] = Coupon(int(amount))

    # ---------- 下單 ----------
    @staticmethod
    def validate_qty(raw) -> int:
        # bool 是 int 的子類別，要特別排除（True 會被當成 1）
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise ShopError(QTY_MSG)
        if not QTY_MIN <= raw <= QTY_MAX:
            raise ShopError(QTY_MSG)
        return raw

    def place_order(self, user, items, client_price=None, client_total=None, coupons=()):
        """items: [(商品編號, 數量原始值)]

        client_price / client_total 代表「前端偷偷夾帶的價格」，
        安全版刻意不使用它們——這就是防止價格竄改的關鍵。
        """
        if user not in self.members:
            raise ShopError("請先登入")
        if not items:
            raise ShopError("購物車是空的")
        coupons = list(coupons)
        if len(coupons) > 1:
            raise ShopError("每筆訂單限用一張優惠券")

        merged: Counter[str] = Counter()
        for pid, raw_qty in items:
            qty = self.validate_qty(raw_qty)
            if pid not in self.products:
                raise ShopError("商品不存在")
            merged[pid] += qty
        # 同一商品拆成好幾行送來時，合併後的數量一樣要在上限內（不然 3 行各 99 件就能買 297 件）
        for qty in merged.values():
            self.validate_qty(qty)
        parsed = list(merged.items())

        # 檢查庫存、檢查優惠券、扣庫存、記錄用券，全部在同一個交易裡
        with self._lock:
            for pid, qty in parsed:
                if self.products[pid].stock < qty:
                    raise ShopError("庫存不足")

            coupon = None
            if coupons:
                coupon = self.coupons.get(coupons[0])
                if coupon is None:
                    raise ShopError("優惠券無效")
                if user in coupon.used_by:
                    raise ShopError("此優惠券已使用過")

            self._simulate_db_latency()           # 檢查完、還沒寫回之間的空檔

            lines = [(pid, qty, self.products[pid].price) for pid, qty in parsed]
            subtotal = sum(qty * price for _, qty, price in lines)
            discount = min(coupon.amount, subtotal) if coupon is not None else 0
            total = subtotal - discount
            fully_discounted = total == 0           # 全額折抵：不必等金流通知，建立時就算付清

            for pid, qty in parsed:
                self.products[pid].stock -= qty
            if coupon is not None:
                coupon.used_by.add(user)

            order = Order(
                oid=str(uuid.uuid4()),
                owner=user,
                lines=lines,
                subtotal=subtotal,
                discount=discount,
                total=total,
                address=self.members[user],
                status="已付款" if fully_discounted else "待付款",
                payment_records=["全額折抵"] if fully_discounted else [],
            )
            self.orders[order.oid] = order
            return order

    # ---------- 查詢 ----------
    def get_order(self, user, oid) -> Order:
        order = self.orders.get(oid)
        # 訂單不存在和不是自己的，回同一個訊息，避免被用來試探哪些編號存在
        if order is None or order.owner != user:
            raise ShopError("無權查看此訂單")
        return order

    # ---------- 付款 ----------
    def handle_payment_notification(self, params: dict) -> Order:
        """金流商伺服器送來的付款通知（Webhook）。"""
        params = dict(params)
        if "signature" not in params:
            raise ShopError("簽章驗證失敗")
        signature = params.pop("signature")
        expected = sign(params, self.payment_secret)
        # 先轉成 bytes 再比對：字串比對遇到中文等非 ASCII 字元會丟 TypeError，偽造的簽章就讓程式當掉
        if not hmac.compare_digest(str(signature).encode(), expected.encode()):
            raise ShopError("簽章驗證失敗")
        # 沒有交易編號就無法防重送；不擋的話 None 會被記成「已處理」，之後別筆沒編號的通知都會被靜默略過
        if not params.get("txn_id"):
            raise ShopError("缺少交易編號")

        order = self.orders.get(params.get("order_id"))
        if order is None:
            raise ShopError("訂單不存在")
        # 沒有金額或不是數字都是「格式錯誤」；和「金額不符」（可能是竄改，資安警訊）分開
        try:
            amount = int(params.get("amount"))
        except (TypeError, ValueError):
            raise ShopError("付款金額格式錯誤") from None
        if amount != order.total:
            raise ShopError("付款金額與訂單不符")

        with self._lock:
            txn = params.get("txn_id")
            if txn in self._processed_payments:
                return order                      # 重送的通知：已處理過，直接略過
            if order.status != "待付款":
                raise ShopError("訂單狀態不允許付款")
            order.status = "已付款"
            order.payment_records.append(txn)
            self._processed_payments.add(txn)
            return order

    def payment_return_page(self, user, oid) -> str:
        """使用者付款後被導回的頁面：只顯示結果，不改訂單狀態。"""
        order = self.get_order(user, oid)
        return f"訂單狀態：{order.status}"

    # ---------- 後台 ----------
    def admin_set_status(self, oid, target) -> Order:
        order = self.orders.get(oid)
        if order is None:
            raise ShopError("訂單不存在")
        if target == "已付款":
            raise ShopError("付款狀態只能由金流通知更新")
        with self._lock:
            allowed = ALLOWED_TRANSITIONS.get(order.status)
            # 不在表上的狀態（理論上不會出現）一律拒絕，不默默當成「哪裡都不能去」
            if allowed is None or target not in allowed:
                raise ShopError(f"不允許從「{order.status}」改為「{target}」")
            if target == "已取消":
                # 取消的訂單把扣掉的庫存還回去（和改狀態在同一個交易裡）
                for pid, qty, _ in order.lines:
                    self.products[pid].stock += qty
            order.status = target
            return order
