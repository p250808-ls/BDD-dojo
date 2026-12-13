"""步驟定義：把中文規格的每一行，對應到實際呼叫商店程式的 Python 程式碼。

設計原則（呼應「規格變異測試」）：
- 「那麼」步驟裡的期望值一律從規格文字讀取，不寫死在程式裡。
  所以只要把規格裡的 1990 改成 1991，測試就一定會變紅。
- 「系統拒絕」一律比對完整訊息，不只檢查「有沒有出錯」。
"""
from __future__ import annotations

import json
import os
import threading
import uuid

import pytest
from pytest_bdd import given, parsers, then, when

from ecommerce_security.shop import Shop, ShopError, sign

TEACHING_SECRET = b"teaching-secret"   # 教學用的金流簽章金鑰；正式環境放在環境變數，不寫進程式


# ---------------------------------------------------------------- 共用物件
@pytest.fixture
def shop():
    """SHOP_IMPL=vulnerable 時改用漏洞版，示範守門員能抓到哪些問題。"""
    if os.environ.get("SHOP_IMPL") == "vulnerable":
        from ecommerce_security.shop_vulnerable import VulnerableShop
        return VulnerableShop(TEACHING_SECRET)
    return Shop(TEACHING_SECRET)


@pytest.fixture
def ctx():
    """存放單一場景執行過程中的結果。"""
    return {"order": None, "error": None, "result": None, "results": []}


def _run(ctx, func, *args, **kwargs):
    """執行操作，把結果或錯誤訊息記在 ctx。"""
    ctx["error"] = None
    try:
        ctx["result"] = func(*args, **kwargs)
        return ctx["result"]
    except ShopError as e:
        ctx["error"] = str(e)
    except Exception as e:  # 漏洞版可能直接當掉，也記下來讓斷言失敗得清楚
        ctx["error"] = f"[程式錯誤] {type(e).__name__}: {e}"
    return None


def _parse_raw(text: str):
    """把規格裡的數量當成「前端送來的 JSON 值」解析：
    0.5 → 小數、"3" → 字串、true → 布林、abc → 原字串。"""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _rows(datatable):
    header, *rows = datatable
    return [dict(zip(header, row, strict=True)) for row in rows]


# ---------------------------------------------------------------- 假如（準備資料）
@given("商店有以下商品:")
def products(shop, datatable):
    for r in _rows(datatable):
        shop.add_product(r["商品編號"], r["單價"], r["庫存"])  # 品名只寫給人看


@given("商店有以下優惠券:")
def coupons(shop, datatable):
    for r in _rows(datatable):
        shop.add_coupon(r["代碼"], r["折抵金額"])


@given(parsers.re(r'會員 "(?P<name>[^"]+)" 已登入'))
def member_logged_in(shop, name):
    shop.add_member(name)


@given(parsers.re(r'"(?P<user>[^"]+)" 已有一筆訂單'))
def existing_order(shop, ctx, user):
    ctx["order"] = shop.place_order(user, [("P001", 1)])


@given(parsers.re(r'"(?P<user>[^"]+)" 另有一筆訂單'))
def another_order(shop, ctx, user):
    ctx["other_order"] = shop.place_order(user, [("P001", 1)])


@given(parsers.re(r'攔截到第一筆訂單的合法付款通知，金額 (?P<amount>\d+)'))
def intercepted_notification(shop, ctx, amount):
    """攻擊者手上有一則金流商真正送出的通知（簽章正確），還沒送給商店。"""
    ctx["intercepted"] = _payment_params(shop, ctx["order"].oid, amount, True)


@given(parsers.re(r'"(?P<user>[^"]+)" 已用優惠券 "(?P<code>[^"]+)" 下過一筆訂單'))
def existing_order_with_coupon(shop, ctx, user, code):
    shop.place_order(user, [("P001", 1)], coupons=[code])


@given(parsers.re(r'"(?P<user>[^"]+)" 有一筆狀態為 "(?P<status>[^"]+)" 的訂單'))
def order_with_status(shop, ctx, user, status):
    order = shop.place_order(user, [("P001", 1)])
    order.status = status  # 直接設定初始狀態，只用於準備測試資料
    ctx["order"] = order


# ---------------------------------------------------------------- 當（執行操作）
ORDER_PATTERN = (
    r'"(?P<user>[^"]+)" 送出訂單，商品 "(?P<pid>[^"]+)" 數量 (?P<qty>[^，]+)'
    r'(?:，並夾帶單價 (?P<cprice>\d+))?'
    r'(?:，並夾帶總金額 (?P<ctotal>\d+))?'
    r'(?:，使用優惠券 "(?P<codes>[^"]+)")?'
)


@when(parsers.re(ORDER_PATTERN))
def submit_order(shop, ctx, user, pid, qty, cprice, ctotal, codes):
    order = _run(
        ctx, shop.place_order, user, [(pid, _parse_raw(qty))],
        client_price=int(cprice) if cprice else None,
        client_total=int(ctotal) if ctotal else None,
        coupons=codes.split(",") if codes else (),
    )
    if order is not None:
        ctx["order"] = order


@when(parsers.re(r'"(?P<user>[^"]+)" 送出訂單，購物車有以下商品:'))
def submit_cart(shop, ctx, user, datatable):
    """一次送出多行商品（同一商品可以出現在好幾行，模擬攻擊者拆單）。"""
    items = [(r["商品編號"], _parse_raw(r["數量"])) for r in _rows(datatable)]
    order = _run(ctx, shop.place_order, user, items)
    if order is not None:
        ctx["order"] = order


@when(parsers.re(r'"(?P<user>[^"]+)" 送出訂單，購物車沒有任何商品'))
def submit_empty_cart(shop, ctx, user):
    _run(ctx, shop.place_order, user, [])


@when(parsers.re(r'"(?P<user>[^"]+)" 查詢這筆訂單'))
def query_order(shop, ctx, user):
    _run(ctx, shop.get_order, user, ctx["order"].oid)


@when(parsers.re(r'"(?P<user>[^"]+)" 查詢訂單編號 "(?P<oid>[^"]+)"'))
def query_order_by_id(shop, ctx, user, oid):
    _run(ctx, shop.get_order, user, oid)


# 並行測試時模擬的資料庫延遲（秒）：讓「檢查」和「寫入」之間有空檔，沒鎖好的程式比較容易被插隊
# （只在掛勾剛好夾在檢查和寫入中間時有用，不是保證，見第 8 章網頁）
DB_DELAY = 0.005


def _concurrent(n, target):
    """讓 n 個執行緒在同一瞬間一起出發。"""
    barrier = threading.Barrier(n)
    results, lock = [], threading.Lock()

    def worker(i):
        barrier.wait()
        try:
            target(i)
            outcome = ("成功", None)
        except ShopError as e:
            outcome = ("失敗", str(e))
        except Exception as e:
            outcome = ("失敗", f"[程式錯誤] {type(e).__name__}: {e}")
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


@when(parsers.re(r'(?P<n>\d+) 位會員同時各購買 "(?P<pid>[^"]+)" (?P<qty>\d+) 件'))
def rush_buy(shop, ctx, n, pid, qty):
    n, qty = int(n), int(qty)
    shop.db_delay = DB_DELAY
    for i in range(n):
        shop.add_member(f"搶購者{i:03d}")
    ctx["results"] = _concurrent(
        n, lambda i: shop.place_order(f"搶購者{i:03d}", [(pid, qty)]))


@when(parsers.re(r'"(?P<user>[^"]+)" 同時送出 (?P<n>\d+) 筆訂單，都使用優惠券 "(?P<code>[^"]+)"'))
def concurrent_coupon(shop, ctx, user, n, code):
    shop.db_delay = DB_DELAY
    ctx["results"] = _concurrent(
        int(n), lambda i: shop.place_order(user, [("P001", 1)], coupons=[code]))


def _payment_params(shop, oid, amount, valid_signature, txn_id="TXN-0001"):
    """txn_id=None：通知裡沒有交易編號（簽章照樣用剩下的參數算，模擬金流商漏送）。"""
    params = {"order_id": oid, "amount": str(amount)}
    if txn_id is not None:
        params["txn_id"] = txn_id
    params["signature"] = sign(params, shop.payment_secret) if valid_signature else "forged"
    return params


@when(parsers.re(r'金流商送來付款通知，金額 (?P<amount>\d+)，簽章(?P<sig>正確|錯誤)'))
def payment_notification(shop, ctx, amount, sig):
    ctx["last_payment"] = _payment_params(shop, ctx["order"].oid, amount, sig == "正確")
    _run(ctx, shop.handle_payment_notification, ctx["last_payment"])


@when(parsers.re(r'金流商送來訂單編號 "(?P<oid>[^"]+)" 的付款通知，金額 (?P<amount>\d+)，簽章(?P<sig>正確|錯誤)'))
def payment_notification_for(shop, ctx, oid, amount, sig):
    """付款通知指定的訂單編號，可能根本不存在（例如攻擊者亂送）。"""
    ctx["last_payment"] = _payment_params(shop, oid, amount, sig == "正確")
    _run(ctx, shop.handle_payment_notification, ctx["last_payment"])


@when(parsers.re(r'金流商送來缺少交易編號的付款通知，金額 (?P<amount>\d+)，簽章正確'))
def payment_without_txn(shop, ctx, amount):
    ctx["last_payment"] = _payment_params(shop, ctx["order"].oid, amount, True, txn_id=None)
    _run(ctx, shop.handle_payment_notification, ctx["last_payment"])


@when(parsers.re(r'金流商送來付款通知，金額寫成 "(?P<amount>[^"]+)"，簽章正確'))
def payment_bad_amount(shop, ctx, amount):
    """金額不是數字，但簽章是用這個金額正確算出來的。"""
    ctx["last_payment"] = _payment_params(shop, ctx["order"].oid, amount, True)
    _run(ctx, shop.handle_payment_notification, ctx["last_payment"])


@when(parsers.re(r'金流商送來付款通知，金額 (?P<amount>\d+)，簽章是 "(?P<signature>[^"]+)"'))
def payment_odd_signature(shop, ctx, amount, signature):
    ctx["last_payment"] = {**_payment_params(shop, ctx["order"].oid, amount, True), "signature": signature}
    _run(ctx, shop.handle_payment_notification, ctx["last_payment"])


@when("攻擊者把通知的訂單編號改成另一筆訂單，沿用原本的簽章送出")
def tamper_order_id(shop, ctx):
    _run(ctx, shop.handle_payment_notification, {**ctx["intercepted"], "order_id": ctx["other_order"].oid})


@when(parsers.re(r'攻擊者把通知的金額改成 (?P<amount>\d+)，沿用原本的簽章送出'))
def tamper_amount(shop, ctx, amount):
    _run(ctx, shop.handle_payment_notification, {**ctx["intercepted"], "amount": amount})


@when(parsers.re(r'金流商送來沒有簽章的付款通知，金額 (?P<amount>\d+)'))
def payment_without_signature(shop, ctx, amount):
    params = _payment_params(shop, ctx["order"].oid, amount, True)
    del params["signature"]
    _run(ctx, shop.handle_payment_notification, params)


@when("金流商送來沒有金額的付款通知，簽章正確")
def payment_without_amount(shop, ctx):
    params = {"order_id": ctx["order"].oid, "txn_id": "TXN-0001"}
    params["signature"] = sign(params, shop.payment_secret)
    _run(ctx, shop.handle_payment_notification, params)


@when("金流商把同一則付款通知再送一次")
def payment_resend(shop, ctx):
    _run(ctx, shop.handle_payment_notification, ctx["last_payment"])


@when(parsers.re(r'"(?P<user>[^"]+)" 直接開啟付款完成頁'))
def open_return_page(shop, ctx, user):
    _run(ctx, shop.payment_return_page, user, ctx["order"].oid)


@when(parsers.re(r'管理員將訂單編號 "(?P<oid>[^"]+)" 改為 "(?P<target>[^"]+)"'))
def admin_change_by_id(shop, ctx, oid, target):
    _run(ctx, shop.admin_set_status, oid, target)


@when(parsers.re(r'管理員將訂單改為 "(?P<target>[^"]+)"'))
def admin_change(shop, ctx, target):
    _run(ctx, shop.admin_set_status, ctx["order"].oid, target)


# ---------------------------------------------------------------- 那麼（檢查結果）
@then("訂單成立")
def order_created(ctx):
    assert ctx["error"] is None, f"預期訂單成立，但被拒絕：{ctx['error']}"
    assert ctx["order"] is not None


@then("操作成功")
def operation_ok(ctx):
    assert ctx["error"] is None, f"預期操作成功，但被拒絕：{ctx['error']}"


@then(parsers.re(r'訂單總金額為 (?P<total>-?\d+)'))
def order_total(ctx, total):
    assert ctx["order"].total == int(total), \
        f"訂單總金額應為 {total}，實際為 {ctx['order'].total}"


@then(parsers.re(r'系統拒絕，訊息為 "(?P<msg>[^"]+)"'))
def rejected(ctx, msg):
    assert ctx["error"] is not None, f"預期系統拒絕（{msg}），但操作成功了"
    assert ctx["error"] == msg, f"拒絕訊息應為「{msg}」，實際為「{ctx['error']}」"


@then(parsers.re(r'商品 "(?P<pid>[^"]+)" 庫存(?:仍)?為 (?P<stock>-?\d+)'))
def stock_is(shop, pid, stock):
    # 規格寫的商品編號不存在也算比對失敗（不是步驟出錯），規格變異把 "P001" 改掉時才判斷得出來
    assert pid in shop.products, f"規格寫的商品 {pid} 不存在"
    actual = shop.products[pid].stock
    assert actual == int(stock), f"商品 {pid} 庫存應為 {stock}，實際為 {actual}"


@then(parsers.re(r'可以看到訂單內容，總金額為 (?P<total>\d+)'))
def can_see_order(ctx, total):
    assert ctx["error"] is None, f"預期可以查看，但被拒絕：{ctx['error']}"
    assert ctx["result"].total == int(total)


@then(parsers.re(r'回應中不包含 "(?P<user>[^"]+)" 的收件地址'))
def no_address_leak(shop, ctx, user):
    address = shop.members[user]
    leaked = [str(x) for x in (ctx["result"], ctx["error"]) if x is not None]
    for text in leaked:
        assert address not in text, f"回應洩漏了 {user} 的收件地址"
    assert ctx["result"] is None, "回應中包含了別人的訂單資料"


@then("訂單編號為隨機的 UUID 格式，不是流水號")
def order_id_unguessable(ctx):
    oid = ctx["order"].oid
    assert not oid.isdigit(), f"訂單編號 {oid} 是流水號，可以被猜測"
    try:
        parsed = uuid.UUID(oid)
    except ValueError:
        pytest.fail(f"訂單編號 {oid} 不是 UUID 格式")
    assert parsed.version == 4, f"訂單編號 {oid} 不是隨機產生的 UUID（v4）"


@then(parsers.re(r'成功的訂單恰好 (?P<n>\d+) 筆'))
def success_count(ctx, n):
    ok = sum(1 for status, _ in ctx["results"] if status == "成功")
    assert ok == int(n), f"成功的訂單應為 {n} 筆，實際為 {ok} 筆"


@then(parsers.re(r'失敗的訂單恰好 (?P<n>\d+) 筆，訊息都是 "(?P<msg>[^"]+)"'))
def failure_count(ctx, n, msg):
    fails = [m for status, m in ctx["results"] if status == "失敗"]
    assert len(fails) == int(n), f"失敗的訂單應為 {n} 筆，實際為 {len(fails)} 筆"
    wrong = {m for m in fails if m != msg}
    assert not wrong, f"失敗訊息應都是「{msg}」，但出現：{wrong}"


@then(parsers.re(r'訂單狀態(?:仍)?為 "(?P<status>[^"]+)"'))
def order_status(ctx, status):
    actual = ctx["order"].status
    assert actual == status, f"訂單狀態應為「{status}」，實際為「{actual}」"


@then(parsers.re(r'另一筆訂單狀態仍為 "(?P<status>[^"]+)"'))
def other_order_status(ctx, status):
    actual = ctx["other_order"].status
    assert actual == status, f"另一筆訂單狀態應為「{status}」，實際為「{actual}」"


@then(parsers.re(r'付款紀錄為 "(?P<records>[^"]+)"'))
def payment_records_are(ctx, records):
    actual = "、".join(str(r) for r in ctx["order"].payment_records)
    assert actual == records, f"付款紀錄應為「{records}」，實際為「{actual}」"


@then(parsers.re(r'頁面顯示 "(?P<text>[^"]+)"'))
def page_shows(ctx, text):
    assert ctx["error"] is None, f"預期頁面打得開，但被拒絕：{ctx['error']}"
    assert ctx["result"] == text, f"頁面應顯示「{text}」，實際為「{ctx['result']}」"


@then(parsers.re(r'收件地址為 "(?P<address>[^"]+)"'))
def address_is(ctx, address):
    assert ctx["error"] is None, f"預期可以查看，但被拒絕：{ctx['error']}"
    actual = ctx["result"].address
    assert actual == address, f"收件地址應為「{address}」，實際為「{actual}」"


@then(parsers.re(r'訂單小計為 (?P<subtotal>\d+)，折抵 (?P<discount>\d+)，總金額為 (?P<total>\d+)'))
def order_breakdown(ctx, subtotal, discount, total):
    order = ctx["order"]
    actual = (order.subtotal, order.discount, order.total)
    assert actual == (int(subtotal), int(discount), int(total)), (
        f"訂單應為小計 {subtotal}、折抵 {discount}、總金額 {total}，"
        f"實際為小計 {actual[0]}、折抵 {actual[1]}、總金額 {actual[2]}")


@then(parsers.re(r'付款紀錄恰好 (?P<n>\d+) 筆'))
def payment_records(ctx, n):
    actual = len(ctx["order"].payment_records)
    assert actual == int(n), f"付款紀錄應為 {n} 筆，實際為 {actual} 筆"
