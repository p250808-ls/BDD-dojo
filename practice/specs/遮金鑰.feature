# language: zh-TW
# 報表會貼到公開的 PR 上，錯誤訊息要先遮住金鑰、拿掉電腦上的資料夾位置。
# 這裡的金鑰全部是假的。
# 規則：只有人可以改這個檔案。AI 想改，要先說明原因、經過你同意。

功能: 錯誤訊息寫進報表前，先遮住金鑰和電腦路徑

  場景大綱: 有名稱的金鑰，名稱留著，值遮住
    當 整理錯誤訊息「<原文>」
    那麼 整理後是「<結果>」

    例子:
      | 原文                                  | 結果                       |
      | API key: FAKE0fake1FAKE2fake3         | API key: （已隱藏）        |
      | KEY=FAKE0fake1FAKE2fake3              | KEY=（已隱藏）             |
      | ENCRYPTION_KEY=FAKE0fake1FAKE2fake3   | ENCRYPTION_KEY=（已隱藏）  |
      | DEPLOY_KEY: FAKE0fake1FAKE2fake3      | DEPLOY_KEY: （已隱藏）     |
      | tokens=123456789:FAKE0fake1FAKE2fake3 | tokens=（已隱藏）          |
      | signing_key=FAKE0fake1FAKE2fake3      | signing_key=（已隱藏）     |
      | AccountKey=FAKE0fake1FAKE2fake3       | AccountKey=（已隱藏）      |
      | auth=FAKE0fake1FAKE2fake3             | auth=（已隱藏）            |
      | jwt=FAKE0fake1FAKE2fake3              | jwt=（已隱藏）             |
      | sid=FAKE0fake1FAKE2fake3              | sid=（已隱藏）             |
      | 密鑰：FAKE0fake1FAKE2fake3            | 密鑰：（已隱藏）           |
      | password=FAKE0fake1FAKE2fake3         | password=（已隱藏）        |
      | AZURE_STORAGE_KEY=FAKE0fake1FAKE2fake3 | AZURE_STORAGE_KEY=（已隱藏） |
      | DEPLOY_KEY_STAGING=FAKE0fake1FAKE2fake3 | DEPLOY_KEY_STAGING=（已隱藏） |
      | Invalid API key FAKE0fake1FAKE2fake3  | Invalid API key （已隱藏） |
      | password=correcthorsebattery          | password=（已隱藏）        |
      | DEPLOY_KEYS=FAKE0fake1FAKE2fake3      | DEPLOY_KEYS=（已隱藏）     |
      | api_key == 'FAKE0fake1FAKE2fake3'     | api_key == '（已隱藏）'    |

  場景大綱: 普通句子一字不差
    當 整理錯誤訊息「<原文>」
    那麼 整理後是「<原文>」

    例子:
      | 原文                                          |
      | 金鑰是空的                                    |
      | password: 必填                                |
      | max_tokens=4096                               |
      | KEY 不存在                                    |
      | API key: 必填                                 |
      | sort_key=created_at_2026                      |
      | assert {'KEY': 'Enter'} == {'KEY': 'Escape'} |
      | password: required                            |
      | api_key: required                             |
      | SyntaxError: Unexpected token: identifier     |
      | basic validation failed                       |
      | Bearer authentication required                |
      | PRIMARY_KEY=order_id_2026                     |
      | 分類是餐飲/交通/娛樂                          |
      | 日期是１１５/３/１                            |
      | sort_keys=created_at_2026                     |
      | assert 'password' == 'content-type'           |

  場景大綱: 電腦上的路徑只留檔名
    當 整理錯誤訊息「<原文>」
    那麼 整理後是「<結果>」

    例子:
      | 原文                             | 結果             |
      | 讀不到 C:\Users\amy\proj\main.py | 讀不到 …/main.py |
      | 讀不到 /home/amy/proj/main.py    | 讀不到 …/main.py |
      | 讀不到/home/amy/x/main.py        | 讀不到…/main.py  |

  場景: 很長的錯誤訊息不會卡住，最後面的金鑰照樣遮住
    當 整理一段 200000 個字的錯誤訊息，最後面是「API key: FAKE0fake1FAKE2fake3」
    那麼 整理時間不超過 5 秒
    而且 整理後的最後面是「API key: （已隱藏）」
