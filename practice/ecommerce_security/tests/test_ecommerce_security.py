"""載入 features/ 資料夾裡所有中文規格，每個場景就是一個測試。"""
from pytest_bdd import scenarios

scenarios("../features")
