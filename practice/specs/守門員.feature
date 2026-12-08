# language: zh-TW
# 守門員（.claude/hooks/guard.py）在 AI 每次改檔案、執行指令之前先看一眼：
# 動到規格或自動關卡，就跳出確認視窗，由你決定。
# 守門員自己出狀況時，要「先擋下來問你」，不可以「當作沒事放行」。
# 規則：只有人可以改這個檔案。AI 想改，要先說明原因、經過你同意。

功能: 守門員：AI 要動規格或關卡時，一定先問人
  會讓測試或覆蓋率失效的設定檔，也算關卡；守門員出錯或跑不起來時，不可以放行。

  場景: 一般的程式檔照常放行
    當 AI 要寫入「practice/ledger/parser.py」
    那麼 守門員放行

  場景大綱: 新增或修改會影響測試或覆蓋率的設定檔，要先問人
    當 AI 要寫入「<檔案>」
    那麼 守門員要求確認

    例子:
      | 檔案                       |
      | practice/.coveragerc       |
      | practice/pytest.ini        |
      | practice/.pytest.ini       |
      | practice/setup.cfg         |
      | practice/tox.ini           |
      | practice/conftest.py       |
      | practice/tests/conftest.py |

  場景大綱: 用指令改這些設定檔，也要先問人
    當 AI 要執行指令「<指令>」
    那麼 守門員要求確認

    例子:
      | 指令                                      |
      | echo "[run]" > practice/.coveragerc       |
      | cp /tmp/x.py practice/tests/conftest.py   |

  場景大綱: 守門員看不懂收到的資料時，先問人
    當 守門員收到「<資料>」
    那麼 守門員要求確認

    例子:
      | 資料          |
      | 這不是 JSON   |
      | []            |
      | {"tool_input": 1} |

  場景大綱: 電腦沒有裝 uv、守門員跑不起來時，擋下動作
    假設 這台電腦沒有裝 uv
    當 照「<設定檔>」的設定，AI 要寫入「practice/specs/新增一筆支出.feature」
    那麼 動作被擋下

    例子:
      | 設定檔                                 |
      | .claude/settings.json                  |
      | starter/project/.claude/settings.json  |
